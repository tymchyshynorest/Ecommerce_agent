-- Rightmove-style Database Schema for Voice Engine

-- Tenants table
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
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

-- Tenant API keys
CREATE TABLE tenant_api_keys (
    id SERIAL PRIMARY KEY,
    tenant_id VARCHAR(50) REFERENCES tenants(tenant_id),
    api_key VARCHAR(100) UNIQUE NOT NULL,
    name VARCHAR(50) NOT NULL,
    permissions JSONB DEFAULT '[]',
    rate_limit INTEGER,
    is_active BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    expires_at TIMESTAMPTZ
);

-- Sessions table (Rightmove-style conversation tracking)
CREATE TABLE sessions (
    session_id VARCHAR(36) PRIMARY KEY,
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
    expires_at TIMESTAMPTZ
);

-- Conversation turns
CREATE TABLE conversation_turns (
    id SERIAL PRIMARY KEY,
    session_id VARCHAR(36) REFERENCES sessions(session_id),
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
    price_mentions JSONB
);

-- Properties table (Rightmove-style)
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
    
    -- Features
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
    
    CONSTRAINT chk_price CHECK (price > 0),
    CONSTRAINT chk_bedrooms CHECK (bedrooms >= 0)
);

-- Property images
CREATE TABLE property_images (
    id SERIAL PRIMARY KEY,
    property_id VARCHAR(20) REFERENCES properties(property_id),
    image_url TEXT NOT NULL,
    caption VARCHAR(200),
    display_order INTEGER DEFAULT 0,
    is_primary BOOLEAN DEFAULT FALSE
);

-- Property viewings
CREATE TABLE property_viewings (
    id SERIAL PRIMARY KEY,
    property_id VARCHAR(20) REFERENCES properties(property_id),
    session_id VARCHAR(36) REFERENCES sessions(session_id),
    viewing_date DATE NOT NULL,
    viewing_time TIME NOT NULL,
    status VARCHAR(20) DEFAULT 'scheduled',
    user_name VARCHAR(100),
    user_email VARCHAR(100),
    user_phone VARCHAR(20),
    notes TEXT,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- Create indexes for performance
CREATE INDEX idx_sessions_tenant_id ON sessions(tenant_id);
CREATE INDEX idx_sessions_user_id ON sessions(user_id);
CREATE INDEX idx_conversation_turns_session_id ON conversation_turns(session_id);
CREATE INDEX idx_properties_price ON properties(price);
CREATE INDEX idx_properties_bedrooms ON properties(bedrooms);
CREATE INDEX idx_properties_location ON properties(latitude, longitude);
CREATE INDEX idx_properties_postcode ON properties(postcode);
CREATE INDEX idx_properties_search ON properties USING GIN(search_tokens);
CREATE INDEX idx_property_images_property_id ON property_images(property_id);
CREATE INDEX idx_property_viewings_property_id ON property_viewings(property_id);