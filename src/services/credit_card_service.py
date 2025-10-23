from azure.core.credentials import AzureKeyCredential
from azure.ai.documentintelligence import DocumentIntelligenceClient
from utils.config import Config
import requests
import re
import logging
import ast

# configurar logging básico
logging.basicConfig(level=getattr(logging, Config.LOG_LEVEL.upper(), logging.INFO))


def analyze_credit_card(card_url: str, return_debug: bool = False):
    """Analisa um documento (URL) procurando informações de cartão de crédito.

    Retorna um dict com keys: card_name, card_number, expiration_date, bank_name
    ou None se não for possível extrair.
    """
    # Criar credencial a partir da chave (AzureKeyCredential espera apenas a chave)
    credential = AzureKeyCredential(Config.SUBSCRIPTION_KEY)

    client = DocumentIntelligenceClient(endpoint=Config.ENDPOINT, credential=credential)

    # Iniciar análise; baixar o documento da URL e enviar os bytes para a API
    try:
        resp = requests.get(card_url, timeout=15)
        resp.raise_for_status()
        document_bytes = resp.content
    except Exception:
        # falha ao baixar o documento; não conseguimos analisar
        return None

    poller = client.begin_analyze_document("prebuilt-creditCard", document_bytes)
    result = poller.result()

    # debug: imprimir estrutura básica do result
    try:
        logging.debug("Document Intelligence result: %s", getattr(result, 'to_dict', lambda: str(result))())
    except Exception:
        print("DEBUG: could not serialize result object for logging")

    # result.documents pode conter objetos; acessamos fields com fallback para dict
    if not hasattr(result, "documents") or not result.documents:
        # fallback: tente extrair texto bruto usando o prebuilt-document e aplicar regex heuristics
        try:
            poller2 = client.begin_analyze_document("prebuilt-document", document_bytes)
            result2 = poller2.result()
        except Exception:
            return None

        # coletar texto de pages/lines se disponíveis
        text_parts = []
        if hasattr(result2, 'content') and result2.content:
            text_parts.append(result2.content)
        if hasattr(result2, 'pages') and result2.pages:
            for p in result2.pages:
                for line in getattr(p, 'lines', []) or []:
                    text_parts.append(getattr(line, 'content', '') or '')

        full_text = "\n".join([t for t in text_parts if t])
        # heurísticas: procurar números com 13-19 dígitos e validar Luhn
        def luhn_checksum(card_number: str) -> bool:
            digits = [int(d) for d in card_number]
            checksum = 0
            dbl = False
            for d in reversed(digits):
                if dbl:
                    d = d * 2
                    if d > 9:
                        d -= 9
                checksum += d
                dbl = not dbl
            return checksum % 10 == 0

        card_number = None
        for m in re.finditer(r"(?:\d[ -]?){13,19}", full_text or ""):
            candidate = re.sub(r"[^0-9]", "", m.group())
            if 13 <= len(candidate) <= 19 and luhn_checksum(candidate):
                card_number = candidate
                break

        # data validade
        exp_match = re.search(r"\b(0[1-9]|1[0-2])[/\-](\d{2,4})\b", full_text or "")
        expiration = None
        if exp_match:
            expiration = exp_match.group(0)

        # nome do titular: heurística - procurar linhas com letras e espaços (exclui linhas com muitos dígitos)
        possible_names = []
        for line in (full_text or "").splitlines():
            if line and re.search(r"[A-Za-zÀ-ÖØ-öø-ÿ]", line) and not re.search(r"\d", line):
                if 3 <= len(line.split()) <= 4:
                    possible_names.append(line.strip())

        name = possible_names[0] if possible_names else None

        out = {
            "card_name": name,
            "card_number": card_number,
            "expiration_date": expiration,
            "bank_name": None,
        }
        if return_debug:
            out["debug"] = {"full_text": full_text}
        return out

    document = result.documents[0]

    # Normalizar acesso a fields
    if isinstance(document, dict):
        fields = document.get("fields", {})
    else:
        fields = getattr(document, "fields", {}) or {}

    def get_field_value(key: str):
        field = fields.get(key)
        if field is None:
            # try alternate key capitalizations (some models use different names)
            alt_keys = [key, key.replace('Cardholder', 'CardHolder'), key.replace('CardHolder', 'Cardholder')]
            for ak in alt_keys:
                if ak in fields:
                    field = fields.get(ak)
                    break
        if field is None:
            return None
        # alguns SDKs retornam objetos com .value, outros dicts, outros strings serializados
        # lidar com string que represente um dict
        if isinstance(field, str):
            try:
                parsed = ast.literal_eval(field)
                if isinstance(parsed, dict):
                    field = parsed
            except Exception:
                # não conseguiu parse, keep string
                pass

        # dict-like
        if isinstance(field, dict):
            # valores podem vir em 'valueString' ou 'content' ou 'value'
            return field.get('valueString') or field.get('value') or field.get('content') or None

        # objeto com atributo 'value' ou 'content'
        return getattr(field, "value", getattr(field, 'content', None))

    out = {
        "card_name": get_field_value("CardholderName"),
        "card_number": get_field_value("CardNumber"),
        "expiration_date": get_field_value("ExpirationDate"),
        "bank_name": get_field_value("Issuer"),
    }
    if return_debug:
        debug_info = {}
        # tentar serializar resultado bruto de maneira segura
        try:
            raw = getattr(result, "to_dict", lambda: None)()
        except Exception:
            raw = None
        debug_info["raw_result"] = raw

        # documentos e campos
        try:
            docs = getattr(result, "documents", None) or []
            debug_info["documents_count"] = len(docs)
            doc_fields = []
            for d in docs:
                if isinstance(d, dict):
                    doc_fields.append(d.get("fields", {}))
                else:
                    # tentar extrair fields attribute
                    f = getattr(d, "fields", None)
                    if isinstance(f, dict):
                        doc_fields.append(f)
                    else:
                        # converter objetos field para dict com .value quando possível
                        fld = {}
                        try:
                            for k, v in (f.items() if isinstance(f, dict) else getattr(f, "items", lambda: [])()):
                                fld[k] = getattr(v, "value", v)
                        except Exception:
                            fld = str(f)
                        doc_fields.append(fld)
            debug_info["document_fields"] = doc_fields
        except Exception:
            debug_info["document_fields"] = None

        # tentar extrair texto de pages/lines
        try:
            pages_text = []
            for p in getattr(result, "pages", []) or []:
                # página pode ter lines
                lines = []
                for line in getattr(p, "lines", []) or []:
                    lines.append(getattr(line, "content", "") or "")
                pages_text.append("\n".join(lines))
            # fallback para content
            if not pages_text and getattr(result, "content", None):
                pages_text = [getattr(result, "content")]
            debug_info["pages_text"] = pages_text
        except Exception:
            debug_info["pages_text"] = None

        out["debug"] = debug_info
    return out


def detect_credit_card_info(card_url: str, show_debug: bool = False):
    """Compatibilidade: wrapper usado por `app.py`.

    Mantém a API antiga que chamava `detect_credit_card_info`.
    """
    return analyze_credit_card(card_url, return_debug=show_debug)