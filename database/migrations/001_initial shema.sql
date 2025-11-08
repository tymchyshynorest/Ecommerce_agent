-- Voice Engine Database Initial Schema
-- Migration: 001_initial_schema
-- Description: Creates all initial tables for the voice engine system

-- Enable UUID extension
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

-- Enable JSONB for better JSON performance
CREATE EXTENSION IF NOT EXISTS "pg_trgm";
CREATE EXTENSION IF NOT EXISTS "btree_gin";

-- Tenants table for multi-tenant architecture
CREATE TABLE tenants (
    tenant_id VARCHAR(50) PRIMARY KEY,
    name VARCHAR(100) NOT NULL,
    description TEXT,
    primary_domain VARCHAR(50) NOT NULL,
    supported_domains JSONB DEFAULT '[]',
    api_configs JSONB DEFAULT '{}',
    features JSONB DEFAULT '{}',
    business_rules JSONB DEFAULT '{}',
    validation_rules JSONB DEFAULT '{}',
    is_active BOOLEAN DEFAULT TRUE,
    rate_limit INTEGER DEFAULT 1000,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW(),
    
    CONSTRAINT chk_rate_limit_positive CHECK (rate_limit > 0)
);

-- Tenant API keys for authentication
CREATE TABLE tenant_api_keys (
    id SERIAL PRIMARY KEY,
    tenant_id VARCHAR(50) NOT NULL REFERENCES tenants(tenant_id) ON DELETE CASCADE,
    api_key VARCHAR(100) UNIQUE NOT NULL,
    name VARCHAR(50) NOT NULL,
    permissions JSONB DEFAULT '[]',
    rate_limit INTEGER,
    is_active BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    expires_at TIMESTAMPTZ,
    
    CONSTRAINT chk_key_rate_limit_positive CHECK (rate_limit IS NULL OR rate_limit > 0)
);

-- Sessions table (Rightmove-style conversation tracking)
CREATE TABLE sessions (
    session_id VARCHAR(36) PRIMARY KEY DEFAULT uuid_generate_v4(),
    tenant_id VARCHAR(50) NOT NULL REFERENCES tenants(tenant_id),
    user_id VARCHAR(50),
    domain VARCHAR(50) NOT NULL,
    status VARCHAR(20) DEFAULT 'active',
    
    -- Rightmove-style conversation flow tracking
    current_step VARCHAR(50) DEFAULT 'initial',
    completed_steps JSONB DEFAULT '[]',
    
    -- Conversation context
    conversation_history JSONB DEFAULT '[]',
    extracted_data JSONB DEFAULT '{}',
    
    -- Rightmove-style property data
    property_data JSONB DEFAULT '{}',
    search_criteria JSONB DEFAULT '{}',
    user_preferences JSONB DEFAULT '{}',
    
    -- Metadata
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW(),
    expires_at TIMESTAMPTZ,
    
    CONSTRAINT chk_status_valid CHECK (status IN ('active', 'closed', 'expired', 'cancelled'))
);

-- Conversation turns for detailed conversation tracking
CREATE TABLE conversation_turns (
    id SERIAL PRIMARY KEY,
    session_id VARCHAR(36) NOT NULL REFERENCES sessions(session_id) ON DELETE CASCADE,
    turn_number INTEGER NOT NULL,
    
    -- User input
    user_input TEXT NOT NULL,
    user_intent VARCHAR(100),
    user_entities JSONB,
    
    -- System response
    system_response TEXT NOT NULL,
    system_intent VARCHAR(100),
    tools_used JSONB,
    
    -- Metadata
    timestamp TIMESTAMPTZ DEFAULT NOW(),
    processing_time INTEGER,
    
    -- Rightmove-style domain fields
    property_references JSONB,
    location_data JSONB,
    price_mentions JSONB,
    
    CONSTRAINT chk_turn_number_positive CHECK (turn_number > 0),
    CONSTRAINT chk_processing_time_positive CHECK (processing_time IS NULL OR processing_time >= 0)
);

-- Properties table (Rightmove-style with comprehensive details)
CREATE TABLE properties (
    id SERIAL PRIMARY KEY,
    property_id VARCHAR(20) UNIQUE NOT NULL,
    address TEXT NOT NULL,
    postcode VARCHAR(10) NOT NULL,
    latitude DECIMAL(10, 8),
    longitude DECIMAL(11, 8),
    
    -- Basic details
    price INTEGER NOT NULL,
    price_qualifier VARCHAR(50),
    property_type VARCHAR(50),
    bedrooms INTEGER,
    bathrooms INTEGER,
    reception_rooms INTEGER,
    
    -- Features and description
    features JSONB DEFAULT '[]',
    description TEXT,
    
    -- Agent details
    agent_id VARCHAR(20),
    agent_name VARCHAR(100),
    agent_phone VARCHAR(20),
    branch_id VARCHAR(20),
    
    -- Status
    status VARCHAR(20) DEFAULT 'available',
    let_agreed BOOLEAN DEFAULT FALSE,
    sold BOOLEAN DEFAULT FALSE,
    
    -- Dates
    added_date DATE DEFAULT CURRENT_DATE,
    updated_date DATE DEFAULT CURRENT_DATE,
    
    -- Rightmove-specific fields
    rightmove_id VARCHAR(20),
    commercial BOOLEAN DEFAULT FALSE,
    development BOOLEAN DEFAULT FALSE,
    students BOOLEAN DEFAULT FALSE,
    auction BOOLEAN DEFAULT FALSE,
    
    -- Search optimization
    search_tokens TSVECTOR,
    
    -- Constraints
    CONSTRAINT chk_price_positive CHECK (price > 0),
    CONSTRAINT chk_bedrooms_non_negative CHECK (bedrooms >= 0),
    CONSTRAINT chk_bathrooms_non_negative CHECK (bathrooms >= 0),
    CONSTRAINT chk_reception_rooms_non_negative CHECK (reception_rooms >= 0),
    CONSTRAINT chk_status_valid CHECK (status IN ('available', 'let_agreed', 'sold', 'withdrawn'))
);

-- Property images table
CREATE TABLE property_images (
    id SERIAL PRIMARY KEY,
    property_id VARCHAR(20) NOT NULL REFERENCES properties(property_id) ON DELETE CASCADE,
    image_url TEXT NOT NULL,
    caption VARCHAR(200),
    display_order INTEGER DEFAULT 0,
    is_primary BOOLEAN DEFAULT FALSE,
    
    CONSTRAINT chk_display_order_non_negative CHECK (display_order >= 0)
);

-- Property viewings table
CREATE TABLE property_viewings (
    id SERIAL PRIMARY KEY,
    property_id VARCHAR(20) NOT NULL REFERENCES properties(property_id),
    session_id VARCHAR(36) REFERENCES sessions(session_id),
    viewing_date DATE NOT NULL,
    viewing_time TIME NOT NULL,
    status VARCHAR(20) DEFAULT 'scheduled',
    user_name VARCHAR(100),
    user_email VARCHAR(100),
    user_phone VARCHAR(20),
    notes TEXT,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    
    CONSTRAINT chk_viewing_status_valid CHECK (status IN ('scheduled', 'confirmed', 'completed', 'cancelled'))
);

-- Domain configurations table
CREATE TABLE domain_configs (
    id SERIAL PRIMARY KEY,
    domain_name VARCHAR(50) UNIQUE NOT NULL,
    config_data JSONB NOT NULL,
    is_active BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

-- Create indexes for performance
CREATE INDEX idx_sessions_tenant_id ON sessions(tenant_id);
CREATE INDEX idx_sessions_user_id ON sessions(user_id);
CREATE INDEX idx_sessions_domain ON sessions(domain);
CREATE INDEX idx_sessions_status ON sessions(status);
CREATE INDEX idx_sessions_created_at ON sessions(created_at);

CREATE INDEX idx_conversation_turns_session_id ON conversation_turns(session_id);
CREATE INDEX idx_conversation_turns_turn_number ON conversation_turns(turn_number);
CREATE INDEX idx_conversation_turns_timestamp ON conversation_turns(timestamp);

CREATE INDEX idx_properties_price ON properties(price);
CREATE INDEX idx_properties_bedrooms ON properties(bedrooms);
CREATE INDEX idx_properties_property_type ON properties(property_type);
CREATE INDEX idx_properties_location ON properties(latitude, longitude);
CREATE INDEX idx_properties_postcode ON properties(postcode);
CREATE INDEX idx_properties_status ON properties(status);
CREATE INDEX idx_properties_search_tokens ON properties USING GIN(search_tokens);

CREATE INDEX idx_property_images_property_id ON property_images(property_id);
CREATE INDEX idx_property_images_display_order ON property_images(display_order);

CREATE INDEX idx_property_viewings_property_id ON property_viewings(property_id);
CREATE INDEX idx_property_viewings_session_id ON property_viewings(session_id);
CREATE INDEX idx_property_viewings_date ON property_viewings(viewing_date);
CREATE INDEX idx_property_viewings_status ON property_viewings(status);

CREATE INDEX idx_tenant_api_keys_tenant_id ON tenant_api_keys(tenant_id);
CREATE INDEX idx_tenant_api_keys_api_key ON tenant_api_keys(api_key);
CREATE INDEX idx_tenant_api_keys_is_active ON tenant_api_keys(is_active);

-- Create function to update search_tokens
CREATE OR REPLACE FUNCTION update_property_search_tokens()
RETURNS TRIGGER AS $$
BEGIN
    NEW.search_tokens = 
        to_tsvector('english', COALESCE(NEW.address, '')) ||
        to_tsvector('english', COALESCE(NEW.postcode, '')) ||
        to_tsvector('english', COALESCE(NEW.description, '')) ||
        to_tsvector('english', COALESCE(NEW.property_type, ''));
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

-- Create trigger for search tokens
CREATE TRIGGER trigger_update_search_tokens
    BEFORE INSERT OR UPDATE ON properties
    FOR EACH ROW
    EXECUTE FUNCTION update_property_search_tokens();

-- Create function to update updated_at timestamp
CREATE OR REPLACE FUNCTION update_updated_at_column()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = NOW();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

-- Create triggers for updated_at
CREATE TRIGGER update_tenants_updated_at
    BEFORE UPDATE ON tenants
    FOR EACH ROW
    EXECUTE FUNCTION update_updated_at_column();

CREATE TRIGGER update_sessions_updated_at
    BEFORE UPDATE ON sessions
    FOR EACH ROW
    EXECUTE FUNCTION update_updated_at_column();

CREATE TRIGGER update_domain_configs_updated_at
    BEFORE UPDATE ON domain_configs
    FOR EACH ROW
    EXECUTE FUNCTION update_updated_at_column();

-- Create view for active properties
CREATE VIEW active_properties AS
SELECT * FROM properties 
WHERE status = 'available' 
AND let_agreed = false 
AND sold = false;

-- Create view for session statistics
CREATE VIEW session_stats AS
SELECT 
    tenant_id,
    COUNT(*) as total_sessions,
    COUNT(*) FILTER (WHERE status = 'active') as active_sessions,
    COUNT(*) FILTER (WHERE status = 'closed') as closed_sessions,
    AVG(EXTRACT(EPOCH FROM (updated_at - created_at))) as avg_session_duration_seconds
FROM sessions 
GROUP BY tenant_id;