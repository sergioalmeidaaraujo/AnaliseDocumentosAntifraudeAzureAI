import streamlit as st
from services.blob_service import upload_blob
from services.credit_card_service import detect_credit_card_info
def configure_interface():
    st.title("upload de arquivo DIO - Desafio 1 - azure ai - fake docs")
    uploaded_file = st.file_uploader("Escolha um arquivo para upload", type=["pdf", "png", "jpg", "jpeg"])
    show_debug = st.checkbox("Mostrar debug (texto OCR / resultado bruto)")
    if uploaded_file is not None:
        filename = uploaded_file.name
        # enviar o arquivo para o Azure Blob Storage
        blob_url = upload_blob(uploaded_file, filename) 
        if blob_url:
            st.write(f"Arquivo '{filename}' carregado com sucesso para o blob storage!")
            credit_card_info = detect_credit_card_info(blob_url, show_debug)
            show_image_and_validation(blob_url, credit_card_info)
        else:
            st.write(f"Falha ao carregar o arquivo {filename} para o blob storage.")
def show_image_and_validation(blob_url, credit_card_info):
    st.image(blob_url, caption="Documento carregado", use_container_width=True)
    st.write("### Resultados da Validação do Cartão de Crédito:")   

    if credit_card_info and credit_card_info["card_name"]:
        st.markdown(f"<h1 style='color: green;'>Cartão de Crédito Válido: {credit_card_info['card_name']}</h1>", unsafe_allow_html=True)
        st.subheader("Informações do Cartão de Crédito Detectadas:")
        st.write(f"nome do titular: {credit_card_info.get('card_name', '')}")
        st.write(f"banco emissor: {credit_card_info.get('bank_name', '')}")
        st.write(f"Data de validade: {credit_card_info.get('expiration_date', '')}")
    else:
        st.markdown("<h1 style='color: red;'>Cartão de Crédito Inválido ou Não Detectado</h1>", unsafe_allow_html=True)
        st.write("Nenhum cartão de crédito válido detectado no documento.")
    # exibir debug se presente
    if credit_card_info and isinstance(credit_card_info, dict) and credit_card_info.get("debug"):
        with st.expander("Debug: texto OCR / resultado bruto", expanded=False):
            st.write(credit_card_info.get("debug"))
if __name__ == "__main__":
    configure_interface()   