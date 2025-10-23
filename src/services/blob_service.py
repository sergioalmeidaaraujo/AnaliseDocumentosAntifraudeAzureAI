import os
import streamlit as st
from azure.storage.blob import BlobServiceClient    
from utils.config import Config
def upload_blob(file, filename):
    try:
        blob_service_client = BlobServiceClient.from_connection_string(Config.AZURE_STORAGE_CONNECTION_STRING)
        container_client = blob_service_client.get_container_client(Config.CONTAINER_NAME)
        blob_client = container_client.get_blob_client(filename)
        blob_client.upload_blob(file, overwrite=True)
        blob_url = blob_client.url
        return blob_url
    except Exception as e:
        st.error(f"Erro ao fazer upload para o Blob Storage: {e}")
        return None