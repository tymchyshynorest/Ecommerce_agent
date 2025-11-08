from sqlalchemy import Column, String, DateTime, Text, JSON, Integer, Boolean
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.sql import func


Base = declarative_base()


class Tenant(Base):
    """Tenant configuration model for multi-tenant architecture"""
    __tablename__ = "tenants"
    
    tenant_id = Column(String(50), primary_key=True)
    name = Column(String(100), nullable=False)
    description = Column(Text)
    contact_email = Column(String(200))
    contact_phone = Column(String(20))
    
    # Domain configuration
    primary_domain = Column(String(50), nullable=False)
    supported_domains = Column(JSON, default=list)
    default_domain = Column(String(50))
    
    # API configurations
    api_configs = Column(JSON, default=dict)
    enabled_apis = Column(JSON, default=list)
    
    # Feature flags and capabilities
    features = Column(JSON, default=dict)
    capabilities = Column(JSON, default=list)
    
    # Rightmove-style business rules
    business_rules = Column(JSON, default=dict)
    validation_rules = Column(JSON, default=dict)
    compliance_rules = Column(JSON, default=dict)
    
    # Rate limiting and quotas
    rate_limit = Column(Integer, default=1000)  # requests per hour
    monthly_quota = Column(Integer)  # monthly request quota
    concurrent_sessions = Column(Integer, default=100)
    
    # Billing and subscription
    subscription_tier = Column(String(50), default="standard")
    billing_plan = Column(String(50))
    is_premium = Column(Boolean, default=False)
    
    # Status and metadata
    is_active = Column(Boolean, default=True)
    is_verified = Column(Boolean, default=False)
    trial_ends_at = Column(DateTime(timezone=True))
    
    # Audit fields
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())
    last_active = Column(DateTime(timezone=True))
    
    def to_dict(self) -> dict:
        """Convert tenant to dictionary"""
        return {
            "tenant_id": self.tenant_id,
            "name": self.name,
            "description": self.description,
            "contact_email": self.contact_email,
            "contact_phone": self.contact_phone,
            "primary_domain": self.primary_domain,
            "supported_domains": self.supported_domains,
            "default_domain": self.default_domain,
            "api_configs": self.api_configs,
            "enabled_apis": self.enabled_apis,
            "features": self.features,
            "capabilities": self.capabilities,
            "business_rules": self.business_rules,
            "validation_rules": self.validation_rules,
            "compliance_rules": self.compliance_rules,
            "rate_limit": self.rate_limit,
            "monthly_quota": self.monthly_quota,
            "concurrent_sessions": self.concurrent_sessions,
            "subscription_tier": self.subscription_tier,
            "billing_plan": self.billing_plan,
            "is_premium": self.is_premium,
            "is_active": self.is_active,
            "is_verified": self.is_verified,
            "trial_ends_at": self.trial_ends_at.isoformat() if self.trial_ends_at else None,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
            "last_active": self.last_active.isoformat() if self.last_active else None
        }
    
    def supports_domain(self, domain: str) -> bool:
        """Check if tenant supports a specific domain"""
        return domain in (self.supported_domains or [])
    
    def get_business_rules(self, domain: str) -> dict:
        """Get business rules for specific domain"""
        rules = self.business_rules or {}
        return rules.get(domain, {})
    
    def get_validation_rules(self, domain: str) -> dict:
        """Get validation rules for specific domain"""
        rules = self.validation_rules or {}
        return rules.get(domain, {})
    
    def can_use_api(self, api_name: str) -> bool:
        """Check if tenant can use specific API"""
        enabled_apis = self.enabled_apis or []
        return api_name in enabled_apis
    
    def get_api_config(self, api_name: str) -> dict:
        """Get API configuration for tenant"""
        api_configs = self.api_configs or {}
        return api_configs.get(api_name, {})
    
    def is_within_rate_limit(self, current_usage: int) -> bool:
        """Check if tenant is within rate limit"""
        return current_usage < self.rate_limit
    
    def get_quota_usage_percentage(self, current_usage: int) -> float:
        """Get quota usage percentage"""
        if not self.monthly_quota:
            return 0.0
        return (current_usage / self.monthly_quota) * 100
    
    def is_trial_active(self) -> bool:
        """Check if trial period is active"""
        if not self.trial_ends_at:
            return False
        
        from datetime import datetime
        return datetime.now().astimezone() < self.trial_ends_at
    
    def update_last_active(self):
        """Update last active timestamp"""
        from datetime import datetime
        self.last_active = datetime.now().astimezone()


class TenantAPIKey(Base):
    """Tenant API key management model"""
    __tablename__ = "tenant_api_keys"
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(String(50), nullable=False, index=True)
    api_key = Column(String(100), nullable=False, unique=True, index=True)
    name = Column(String(50), nullable=False)
    description = Column(Text)
    
    # Permissions and scopes
    permissions = Column(JSON, default=list)
    scopes = Column(JSON, default=list)
    rate_limit = Column(Integer)  # Override tenant rate limit
    
    # Status and validity
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    expires_at = Column(DateTime(timezone=True))
    last_used = Column(DateTime(timezone=True))
    usage_count = Column(Integer, default=0)
    
    # Security
    ip_whitelist = Column(JSON, default=list)
    user_agent_restrictions = Column(JSON, default=list)
    
    def to_dict(self) -> dict:
        """Convert API key to dictionary"""
        return {
            "id": self.id,
            "tenant_id": self.tenant_id,
            "api_key": self.api_key[:8] + "..." if self.api_key else None,  # Mask full key
            "name": self.name,
            "description": self.description,
            "permissions": self.permissions,
            "scopes": self.scopes,
            "rate_limit": self.rate_limit,
            "is_active": self.is_active,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "expires_at": self.expires_at.isoformat() if self.expires_at else None,
            "last_used": self.last_used.isoformat() if self.last_used else None,
            "usage_count": self.usage_count,
            "ip_whitelist": self.ip_whitelist,
            "user_agent_restrictions": self.user_agent_restrictions
        }
    
    def has_permission(self, permission: str) -> bool:
        """Check if API key has specific permission"""
        return permission in (self.permissions or [])
    
    def has_scope(self, scope: str) -> bool:
        """Check if API key has specific scope"""
        return scope in (self.scopes or [])
    
    def is_valid(self) -> bool:
        """Check if API key is valid and not expired"""
        if not self.is_active:
            return False
        
        if self.expires_at:
            from datetime import datetime
            return datetime.now().astimezone() < self.expires_at
        
        return True
    
    def can_access_ip(self, ip_address: str) -> bool:
        """Check if IP address is allowed"""
        whitelist = self.ip_whitelist or []
        if not whitelist:  # No restrictions
            return True
        
        return ip_address in whitelist
    
    def can_access_user_agent(self, user_agent: str) -> bool:
        """Check if user agent is allowed"""
        restrictions = self.user_agent_restrictions or []
        if not restrictions:  # No restrictions
            return True
        
        # Check if user agent matches any restriction pattern
        import re
        for pattern in restrictions:
            if re.search(pattern, user_agent, re.IGNORECASE):
                return True
        
        return False
    
    def record_usage(self):
        """Record API key usage"""
        from datetime import datetime
        self.last_used = datetime.now().astimezone()
        self.usage_count += 1


class TenantUsage(Base):
    """Tenant usage tracking model"""
    __tablename__ = "tenant_usage"
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(String(50), nullable=False, index=True)
    date = Column(String(10), nullable=False, index=True)  # YYYY-MM-DD format
    
    # Usage counters
    request_count = Column(Integer, default=0)
    session_count = Column(Integer, default=0)
    tool_execution_count = Column(Integer, default=0)
    api_call_count = Column(Integer, default=0)
    
    # Domain usage
    domain_usage = Column(JSON, default=dict)
    
    # Error tracking
    error_count = Column(Integer, default=0)
    rate_limit_exceeded = Column(Integer, default=0)
    
    # Performance metrics
    average_response