import logging
import httpx
from typing import Dict, Any, Optional, List
from dataclasses import dataclass
from utils.error_handler import ServiceError
from business.config.loader import ConfigLoader


logger = logging.getLogger(__name__)


@dataclass
class APIResponse:
    """Standardized API response format"""
    success: bool
    data: Optional[Dict[str, Any]] = None
    error: Optional[str] = None
    status_code: int = 200
    metadata: Optional[Dict[str, Any]] = None


class APIAdapter:
    """Adapter for external API integrations with retry logic and error handling"""
    
    def __init__(self, tenant_id: str):
        self.tenant_id = tenant_id
        self.logger = logging.getLogger(__name__)
        self._client = None
        self.max_retries = 3
        self.timeout = 30.0
    
    @property
    def client(self):
        """Lazy initialization of HTTP client"""
        if self._client is None:
            self._client = httpx.AsyncClient(
                timeout=self.timeout,
                limits=httpx.Limits(max_connections=100, max_keepalive_connections=20)
            )
        return self._client
    
    async def make_request(self, 
                          method: str, 
                          url: str, 
                          headers: Optional[Dict[str, str]] = None,
                          params: Optional[Dict[str, Any]] = None,
                          json_data: Optional[Dict[str, Any]] = None,
                          api_name: str = "unknown") -> APIResponse:
        """Make HTTP request with retry logic and error handling"""
        last_exception = None
        
        for attempt in range(self.max_retries):
            try:
                self.logger.info(f"API request attempt {attempt + 1} to {api_name}: {method} {url}")
                
                response = await self.client.request(
                    method=method.upper(),
                    url=url,
                    headers=headers,
                    params=params,
                    json=json_data
                )
                
                # Log request details for monitoring
                self.logger.debug(f"API {api_name} response status: {response.status_code}")
                
                if response.status_code < 400:
                    # Successful response
                    try:
                        response_data = response.json() if response.content else {}
                    except Exception:
                        response_data = {"raw_response": response.text}
                    
                    return APIResponse(
                        success=True,
                        data=response_data,
                        status_code=response.status_code,
                        metadata={
                            "api_name": api_name,
                            "attempt": attempt + 1,
                            "url": url
                        }
                    )
                else:
                    # HTTP error
                    error_msg = f"HTTP {response.status_code} from {api_name}"
                    if response.status_code >= 500:
                        # Server error - retry
                        self.logger.warning(f"Server error from {api_name}, attempt {attempt + 1}")
                        last_exception = Exception(error_msg)
                        continue
                    else:
                        # Client error - don't retry
                        return APIResponse(
                            success=False,
                            error=error_msg,
                            status_code=response.status_code,
                            metadata={
                                "api_name": api_name,
                                "attempt": attempt + 1,
                                "url": url
                            }
                        )
                        
            except httpx.TimeoutException as e:
                last_exception = e
                self.logger.warning(f"Timeout from {api_name}, attempt {attempt + 1}")
                continue
                
            except httpx.NetworkError as e:
                last_exception = e
                self.logger.warning(f"Network error from {api_name}, attempt {attempt + 1}")
                continue
                
            except Exception as e:
                last_exception = e
                self.logger.error(f"Unexpected error from {api_name}: {str(e)}")
                break
        
        # All retries failed
        error_msg = f"All {self.max_retries} attempts failed for {api_name}"
        if last_exception:
            error_msg += f": {str(last_exception)}"
            
        return APIResponse(
            success=False,
            error=error_msg,
            status_code=500,
            metadata={
                "api_name": api_name,
                "attempts": self.max_retries,
                "url": url
            }
        )
    
    async def get_rightmove_properties(self, search_params: Dict[str, Any]) -> APIResponse:
        """Adapter for Rightmove API property search"""
        try:
            # Get Rightmove API configuration
            api_config = await ConfigLoader.get_api_config("rightmove")
            base_url = api_config.get("base_url", "https://api.rightmove.com/v1")
            
            # Build request parameters
            headers = await self._get_rightmove_headers()
            params = self._build_rightmove_search_params(search_params)
            
            url = f"{base_url}/properties/search"
            
            response = await self.make_request(
                method="GET",
                url=url,
                headers=headers,
                params=params,
                api_name="rightmove_search"
            )
            
            if response.success:
                # Transform Rightmove response to standard format
                transformed_data = self._transform_rightmove_response(response.data)
                response.data = transformed_data
            
            return response
            
        except Exception as e:
            self.logger.error(f"Rightmove property search failed: {str(e)}")
            return APIResponse(
                success=False,
                error=f"Rightmove API error: {str(e)}",
                status_code=500
            )
    
    async def get_rightmove_property_details(self, property_id: str) -> APIResponse:
        """Adapter for Rightmove API property details"""
        try:
            api_config = await ConfigLoader.get_api_config("rightmove")
            base_url = api_config.get("base_url", "https://api.rightmove.com/v1")
            
            headers = await self._get_rightmove_headers()
            
            url = f"{base_url}/properties/{property_id}"
            
            response = await self.make_request(
                method="GET",
                url=url,
                headers=headers,
                api_name="rightmove_details"
            )
            
            if response.success:
                # Transform property details
                transformed_data = self._transform_rightmove_property_details(response.data)
                response.data = transformed_data
            
            return response
            
        except Exception as e:
            self.logger.error(f"Rightmove property details failed: {str(e)}")
            return APIResponse(
                success=False,
                error=f"Rightmove details API error: {str(e)}",
                status_code=500
            )
    
    async def schedule_rightmove_viewing(self, viewing_data: Dict[str, Any]) -> APIResponse:
        """Adapter for Rightmove API viewing scheduling"""
        try:
            api_config = await ConfigLoader.get_api_config("rightmove")
            base_url = api_config.get("base_url", "https://api.rightmove.com/v1")
            
            headers = await self._get_rightmove_headers()
            
            url = f"{base_url}/viewings/schedule"
            
            response = await self.make_request(
                method="POST",
                url=url,
                headers=headers,
                json_data=viewing_data,
                api_name="rightmove_schedule_viewing"
            )
            
            return response
            
        except Exception as e:
            self.logger.error(f"Rightmove viewing scheduling failed: {str(e)}")
            return APIResponse(
                success=False,
                error=f"Rightmove scheduling API error: {str(e)}",
                status_code=500
            )
    
    async def get_uber_eats_restaurants(self, location: str, cuisine: Optional[str] = None) -> APIResponse:
        """Adapter for Uber Eats API restaurant search"""
        try:
            api_config = await ConfigLoader.get_api_config("uber_eats")
            base_url = api_config.get("base_url", "https://api.uber.com/v1/eats")
            
            headers = await self._get_uber_eats_headers()
            params = {
                "location": location,
                "cuisine": cuisine
            }
            
            url = f"{base_url}/restaurants"
            
            response = await self.make_request(
                method="GET",
                url=url,
                headers=headers,
                params=params,
                api_name="uber_eats_restaurants"
            )
            
            if response.success:
                transformed_data = self._transform_uber_eats_response(response.data)
                response.data = transformed_data
            
            return response
            
        except Exception as e:
            self.logger.error(f"Uber Eats restaurant search failed: {str(e)}")
            return APIResponse(
                success=False,
                error=f"Uber Eats API error: {str(e)}",
                status_code=500
            )
    
    async def place_uber_eats_order(self, order_data: Dict[str, Any]) -> APIResponse:
        """Adapter for Uber Eats API order placement"""
        try:
            api_config = await ConfigLoader.get_api_config("uber_eats")
            base_url = api_config.get("base_url", "https://api.uber.com/v1/eats")
            
            headers = await self._get_uber_eats_headers()
            
            url = f"{base_url}/orders"
            
            response = await self.make_request(
                method="POST",
                url=url,
                headers=headers,
                json_data=order_data,
                api_name="uber_eats_order"
            )
            
            return response
            
        except Exception as e:
            self.logger.error(f"Uber Eats order placement failed: {str(e)}")
            return APIResponse(
                success=False,
                error=f"Uber Eats order API error: {str(e)}",
                status_code=500
            )
    
    async def get_nhs_health_advice(self, symptoms: List[str], age: int) -> APIResponse:
        """Adapter for NHS API health advice"""
        try:
            api_config = await ConfigLoader.get_api_config("nhs")
            base_url = api_config.get("base_url", "https://api.nhs.uk/health")
            
            headers = await self._get_nhs_headers()
            
            url = f"{base_url}/advice"
            
            response = await self.make_request(
                method="POST",
                url=url,
                headers=headers,
                json_data={
                    "symptoms": symptoms,
                    "age": age
                },
                api_name="nhs_health_advice"
            )
            
            return response
            
        except Exception as e:
            self.logger.error(f"NHS health advice failed: {str(e)}")
            return APIResponse(
                success=False,
                error=f"NHS API error: {str(e)}",
                status_code=500
            )
    
    async def _get_rightmove_headers(self) -> Dict[str, str]:
        """Get headers for Rightmove API"""
        api_config = await ConfigLoader.get_api_config("rightmove")
        api_key = api_config.get("api_key", "")
        
        return {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "User-Agent": f"VoiceEngine/{self.tenant_id}",
            "Accept": "application/json"
        }
    
    async def _get_uber_eats_headers(self) -> Dict[str, str]:
        """Get headers for Uber Eats API"""
        api_config = await ConfigLoader.get_api_config("uber_eats")
        api_key = api_config.get("api_key", "")
        
        return {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "Accept": "application/json"
        }
    
    async def _get_nhs_headers(self) -> Dict[str, str]:
        """Get headers for NHS API"""
        api_config = await ConfigLoader.get_api_config("nhs")
        api_key = api_config.get("api_key", "")
        
        return {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "Accept": "application/json"
        }
    
    def _build_rightmove_search_params(self, search_params: Dict[str, Any]) -> Dict[str, Any]:
        """Build Rightmove API search parameters"""
        params = {
            "location": search_params.get("location", ""),
            "minPrice": search_params.get("min_price"),
            "maxPrice": search_params.get("max_price"),
            "minBedrooms": search_params.get("min_bedrooms"),
            "maxBedrooms": search_params.get("max_bedrooms"),
            "propertyType": search_params.get("property_type"),
            "sortType": search_params.get("sort_type", "price"),
            "pageSize": search_params.get("page_size", 20),
            "numberOfPropertiesPerPage": search_params.get("properties_per_page", 20)
        }
        
        # Remove None values
        return {k: v for k, v in params.items() if v is not None}
    
    def _transform_rightmove_response(self, data: Dict[str, Any]) -> Dict[str, Any]:
        """Transform Rightmove API response to standard format"""
        properties = data.get("properties", [])
        
        transformed_properties = []
        for prop in properties:
            transformed_properties.append({
                "id": prop.get("id"),
                "address": f"{prop.get('displayAddress', '')}",
                "price": prop.get("price", {}).get("amount"),
                "currency": prop.get("price", {}).get("currency", "GBP"),
                "bedrooms": prop.get("bedrooms"),
                "bathrooms": prop.get("bathrooms"),
                "property_type": prop.get("propertySubType"),
                "description": prop.get("summary"),
                "images": [img.get("url") for img in prop.get("images", [])],
                "agent": {
                    "name": prop.get("customer", {}).get("branchName"),
                    "phone": prop.get("customer", {}).get("contactTelephone")
                },
                "location": {
                    "latitude": prop.get("location", {}).get("latitude"),
                    "longitude": prop.get("location", {}).get("longitude")
                }
            })
        
        return {
            "properties": transformed_properties,
            "total_results": data.get("resultCount", 0),
            "search_parameters": data.get("searchParameters", {})
        }
    
    def _transform_rightmove_property_details(self, data: Dict[str, Any]) -> Dict[str, Any]:
        """Transform Rightmove property details to standard format"""
        return {
            "id": data.get("id"),
            "address": data.get("displayAddress"),
            "price": data.get("price", {}).get("amount"),
            "detailed_description": data.get("text", {}).get("description"),
            "key_features": data.get("keyFeatures", []),
            "bedrooms": data.get("bedrooms"),
            "bathrooms": data.get("bathrooms"),
            "reception_rooms": data.get("receptionRooms"),
            "property_type": data.get("propertySubType"),
            "tenure": data.get("tenure", {}).get("tenureType"),
            "floor_plan": data.get("floorPlan", []),
            "epc": data.get("epc", {}),
            "location": {
                "latitude": data.get("location", {}).get("latitude"),
                "longitude": data.get("location", {}).get("longitude")
            },
            "agent": {
                "name": data.get("customer", {}).get("branchName"),
                "phone": data.get("customer", {}).get("contactTelephone"),
                "email": data.get("customer", {}).get("contactEmail")
            }
        }
    
    def _transform_uber_eats_response(self, data: Dict[str, Any]) -> Dict[str, Any]:
        """Transform Uber Eats response to standard format"""
        restaurants = data.get("restaurants", [])
        
        transformed_restaurants = []
        for restaurant in restaurants:
            transformed_restaurants.append({
                "id": restaurant.get("id"),
                "name": restaurant.get("name"),
                "cuisine": restaurant.get("cuisine"),
                "rating": restaurant.get("rating"),
                "delivery_time": restaurant.get("deliveryTime"),
                "delivery_fee": restaurant.get("deliveryFee", {}).get("amount"),
                "minimum_order": restaurant.get("minimumOrder", {}).get("amount"),
                "is_open": restaurant.get("isOpen"),
                "image_url": restaurant.get("imageUrl"),
                "address": restaurant.get("address")
            })
        
        return {
            "restaurants": transformed_restaurants,
            "total_count": len(transformed_restaurants)
        }
    
    async def close(self):
        """Close HTTP client"""
        if self._client:
            await self._client.aclose()