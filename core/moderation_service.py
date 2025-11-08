import logging
from typing import Dict, Any, List
from dataclasses import dataclass
from openai import AsyncOpenAI
from utils.error_handler import ServiceError


@dataclass
class ModerationResult:
    is_approved: bool
    flags: List[str]
    confidence: float
    reason: str = ""


class ModerationService:
    """Content moderation service"""
    
    def __init__(self, tenant_id: str):
        self.tenant_id = tenant_id
        self.logger = logging.getLogger(__name__)
        self.client = AsyncOpenAI()
        self.moderation_categories = [
            "hate", "hate/threatening", "self-harm", "sexual", "sexual/minors",
            "violence", "violence/graphic"
        ]
    
    async def check_content(self, text: str) -> ModerationResult:
        """Check content for inappropriate material"""
        try:
            # Use OpenAI moderation API
            response = await self.client.moderations.create(input=text)
            result = response.results[0]
            
            flags = []
            for category in self.moderation_categories:
                if getattr(result.categories, category):
                    flags.append(category)
            
            is_approved = not result.flagged
            confidence = max([
                getattr(result.category_scores, category) 
                for category in self.moderation_categories
            ]) if flags else 0.0
            
            reason = "Content approved" if is_approved else f"Flagged categories: {', '.join(flags)}"
            
            self.logger.info(f"Moderation check: approved={is_approved}, flags={flags}")
            
            return ModerationResult(
                is_approved=is_approved,
                flags=flags,
                confidence=confidence,
                reason=reason
            )
            
        except Exception as e:
            self.logger.error(f"Moderation check failed: {str(e)}")
            # Fail open in case of moderation service failure
            return ModerationResult(
                is_approved=True,
                flags=[],
                confidence=0.0,
                reason="Moderation service unavailable, content approved"
            )
    
    async def check_business_rules(self, text: str, domain: str) -> ModerationResult:
        """Check content against domain-specific business rules"""
        try:
            # Implement domain-specific business rule checking
            business_rules = await self._get_domain_business_rules(domain)
            
            flags = []
            for rule in business_rules.get("prohibited_content", []):
                if rule.lower() in text.lower():
                    flags.append(f"business_rule:{rule}")
            
            is_approved = len(flags) == 0
            reason = "Passed business rules" if is_approved else f"Violated rules: {', '.join(flags)}"
            
            return ModerationResult(
                is_approved=is_approved,
                flags=flags,
                confidence=1.0 if flags else 0.0,
                reason=reason
            )
            
        except Exception as e:
            self.logger.error(f"Business rules check failed: {str(e)}")
            return ModerationResult(
                is_approved=True,
                flags=[],
                confidence=0.0,
                reason="Business rules check failed, content approved"
            )
    
    async def _get_domain_business_rules(self, domain: str) -> Dict[str, Any]:
        """Get business rules for domain"""
        # This would typically come from configuration
        rules = {
            "real_estate": {
                "prohibited_content": ["discrimination", "fair housing", "redlining"],
                "required_disclosures": ["fees", "deposits", "availability"]
            },
            "healthcare": {
                "prohibited_content": ["medical advice", "prescription", "diagnosis"],
                "required_disclosures": ["privacy", "consent", "limitations"]
            }
        }
        return rules.get(domain, {})