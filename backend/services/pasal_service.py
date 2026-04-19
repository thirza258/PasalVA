import requests
from backend.core.config import get_settings
from typing import List, Optional, Dict, Any

settings = get_settings()

class PasalService:
    def __init__(self):
        self.base_url = settings.PASAL_BASE_URL
        self.api_key = settings.PASAL_API_KEY
        
        if not self.api_key:
            raise ValueError("PASAL_API_KEY is not set in environment variables or config.")
        
    def search_pasal(self,
        query: str,
        type: Optional[str] = None,
        limit: Optional[int] = None,
        api_key: Optional[str] = None,
        timeout: int = 10
    ) -> Dict[str, Any]:
        # Resolve API key
        api_key = self.api_key
        if not api_key:
            raise ValueError("PASAL_API_KEY is not set")

        headers = {
            "Authorization": f"Bearer {api_key}"
        }
        
        params = {
            "q": query
        }

        if type is not None:
            params["type"] = type

        if limit is not None:
            params["limit"] = limit

        SEARCH_URL = f"{self.base_url}/search"

        try:
            response = requests.get(
                SEARCH_URL,
                headers=headers,
                params=params,
                timeout=timeout
            )
            response.raise_for_status() 

            return response.json()

        except requests.exceptions.RequestException as e:
            raise RuntimeError(f"Pasal API request failed: {str(e)}") from e
        
    def search_peraturan(self,
        type: Optional[str] = None,
        year: Optional[int] = None,
        status: Optional[str] = None,
        limit: Optional[int] = None,
        offset: Optional[int] = None,
        api_key: Optional[str] = None,
        timeout: int = 10
    ) -> Dict[str, Any]:
       
        # Resolve API key
        api_key = self.api_key
        if not api_key:
            raise ValueError("PASAL_API_KEY is not set")

        headers = {
            "Authorization": f"Bearer {api_key}"
        }

        params = {}

        if type is not None:
            params["type"] = type

        if year is not None:
            params["year"] = year

        if status is not None:
            params["status"] = status

        if limit is not None:
            params["limit"] = limit

        if offset is not None:
            params["offset"] = offset

        LAW_URL = f"{self.base_url}/laws"

        try:
            response = requests.get(
                LAW_URL,
                headers=headers,
                params=params,
                timeout=timeout
            )
            response.raise_for_status() 

            return response.json()

        except requests.exceptions.RequestException as e:
            raise RuntimeError(f"Pasal API request failed: {str(e)}") from e
        
    def search_hukum_detail(self,
        frbr_uri: str,
        api_key: Optional[str] = None,
        timeout: int = 10
    ) -> Dict[str, Any]:
        api_key = self.api_key
        if not api_key:
            raise ValueError("PASAL_API_KEY is not set")

        headers = {
            "Authorization": f"Bearer {api_key}"
        }

        LAW_URL = f"{self.base_url}/laws/{frbr_uri}"

        try:
            response = requests.get(
                LAW_URL,
                headers=headers,
                timeout=timeout
            )
            response.raise_for_status() 

            return response.json()

        except requests.exceptions.RequestException as e:
            raise RuntimeError(f"Pasal API request failed: {str(e)}") from e
        
    def get_frbr_uri(self, response: Dict[str, Any]) -> List[str]:
        uris = []
        
        for item in response.get("results", []):
            uri = item.get("work", {}).get("frbr_uri")
            if uri and uri not in uris:
                uris.append(uri)
                
        for item in response.get("did_you_mean", []):
            uri = item.get("work", {}).get("frbr_uri")
            if uri and uri not in uris:
                uris.append(uri)
                
        return uris
    
    def get_snippet(self, response: Dict[str, Any]) -> List[str]:
        snippet = []
        
        for item in response.get("results", []):
            if "snippet" in item:
                snippet.append(item["snippet"])
        
        return snippet
    
    def get_metadata_from_response(self, response: Dict[str, Any]) -> List[Dict[str, Any]]:
        metadata_list = []
        
        for item in response.get("results", []):
            metadata = item.get("metadata")
            work = item.get("work")
            metadata["frbr_uri"] = work.get("frbr_uri") if work else None
            metadata["title"] = work.get("title") if work else None
            metadata["type"] = work.get("type") if work else None
            metadata["status"] = work.get("status") if work else None
            metadata["year"] = work.get("year") if work else None
            metadata["number"] = work.get("number") if work else None
            
            if metadata:
                metadata_list.append(metadata)
        
        return metadata_list
    
    
