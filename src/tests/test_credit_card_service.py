import sys
import os
import types
import unittest
from unittest.mock import patch, MagicMock

# garantir que o diretório src esteja no path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

# Criar stubs mínimos para azure.ai.documentintelligence se o pacote não estiver instalado,
# assim os testes podem rodar offline/mocked.
if 'azure.ai.documentintelligence' not in sys.modules:
    azure_mod = types.ModuleType('azure')
    azure_ai = types.ModuleType('azure.ai')
    docint_mod = types.ModuleType('azure.ai.documentintelligence')
    models_mod = types.ModuleType('azure.ai.documentintelligence.models')

    # adicionar classes/factories mínimas esperadas pelo código
    def _fake_client(*args, **kwargs):
        class FakeClient:
            def begin_analyze_document(self, *a, **k):
                return None
        return FakeClient()

    docint_mod.DocumentIntelligenceClient = _fake_client
    models_mod.AnalyzeDocumentRequest = lambda *a, **k: None

    sys.modules['azure'] = azure_mod
    sys.modules['azure.ai'] = azure_ai
    sys.modules['azure.ai.documentintelligence'] = docint_mod
    sys.modules['azure.ai.documentintelligence.models'] = models_mod
    # stub para azure.core.credentials
    core_mod = types.ModuleType('azure.core')
    creds_mod = types.ModuleType('azure.core.credentials')
    class AzureKeyCredential:
        def __init__(self, key):
            self.key = key
    creds_mod.AzureKeyCredential = AzureKeyCredential
    sys.modules['azure.core'] = core_mod
    sys.modules['azure.core.credentials'] = creds_mod

from services.credit_card_service import analyze_credit_card


class FakePoller:
    def __init__(self, result):
        self._result = result

    def result(self):
        return self._result


class TestCreditCardService(unittest.TestCase):
    def test_analyze_credit_card_returns_expected_fields(self):
        # construir resultado fake esperado pela função
        doc_fields = {
            'CardholderName': types.SimpleNamespace(value='João Silva'),
            'CardNumber': types.SimpleNamespace(value='4111111111111111'),
            'ExpirationDate': types.SimpleNamespace(value='12/26'),
            'Issuer': types.SimpleNamespace(value='Banco X')
        }
        fake_document = types.SimpleNamespace(fields=doc_fields)
        fake_result = types.SimpleNamespace(documents=[fake_document])

        fake_poller = FakePoller(fake_result)

        # patch DocumentIntelligenceClient para retornar um objeto com begin_analyze_document
        with patch('services.credit_card_service.DocumentIntelligenceClient') as MockClient:
            mock_client_instance = MockClient.return_value
            mock_client_instance.begin_analyze_document.return_value = fake_poller

            res = analyze_credit_card('https://example.com/fake.pdf')

            self.assertIsInstance(res, dict)
            self.assertEqual(res.get('card_name'), 'João Silva')
            self.assertEqual(res.get('card_number'), '4111111111111111')
            self.assertEqual(res.get('expiration_date'), '12/26')
            self.assertEqual(res.get('bank_name'), 'Banco X')


if __name__ == '__main__':
    unittest.main()
