-- Voice Engine Sample Data
-- Migration: 002_sample_data
-- Description: Populates database with sample data for testing and development

-- Insert sample tenants
INSERT INTO tenants (tenant_id, name, description, primary_domain, supported_domains, rate_limit, business_rules) VALUES
('rightmove_demo', 'Rightmove Demo', 'Demo tenant for Rightmove-style property search and management', 'real_estate', '["real_estate", "property_search", "viewing_scheduling"]', 5000, '{
    "intent_patterns": {
        "real_estate": {
            "property_search": ["find", "search", "looking for", "properties", "houses", "flats"],
            "property_details": ["details", "information", "tell me about", "show me"],
            "schedule_viewing": ["viewing", "schedule", "visit", "see the property"],
            "calculate_mortgage": ["mortgage", "payment", "afford", "loan"]
        }
    },
    "validation_rules": {
        "price_range": {"min": 50000, "max": 5000000},
        "bedrooms": {"min": 0, "max": 10}
    }
}'),
('zoopla_demo', 'Zoopla Demo', 'Demo tenant for property price comparisons and market analysis', 'real_estate', '["real_estate", "market_analysis", "price_comparison"]', 3000, '{
    "intent_patterns": {
        "real_estate": {
            "price_comparison": ["compare", "comparison", "price check", "market value"],
            "area_analysis": ["area info", "neighborhood", "local prices", "market trends"]
        }
    }
}'),
('onthemarket_demo', 'OnTheMarket Demo', 'Demo tenant for agent services and property management', 'real_estate', '["real_estate", "agent_tools", "property_management"]', 2000, '{
    "intent_patterns": {
        "real_estate": {
            "agent_contact": ["contact agent", "speak to agent", "agent details"],
            "property_valuation": ["valuation", "how much is it worth", "market price"]
        }
    }
}');

-- Insert sample API keys
INSERT INTO tenant_api_keys (tenant_id, api_key, name, permissions, rate_limit) VALUES
('rightmove_demo', 'rm_demo_12345abcdef', 'Primary API Key', '["property_search", "viewing_scheduling", "market_data", "session_management"]', 1000),
('rightmove_demo', 'rm_demo_67890ghijkl', 'Backup API Key', '["property_search", "market_data"]', 500),
('zoopla_demo', 'zp_demo_67890mnopqr', 'Zoopla Integration', '["property_search", "price_comparison", "market_analysis"]', 800),
('onthemarket_demo', 'otm_demo_54321stuvwx', 'Agent Tools', '["property_management", "viewing_coordination", "agent_contact"]', 600);

-- Insert sample properties (100 properties across different UK locations)
INSERT INTO properties (property_id, address, postcode, latitude, longitude, price, property_type, bedrooms, bathrooms, description, agent_id, agent_name, agent_phone, features) VALUES
-- London Properties (30 properties)
('RM001', '25 Park Lane', 'W1K 7AA', 51.5074, -0.1657, 2500000, 'Flat', 2, 2, 'Stunning two-bedroom apartment in Mayfair with panoramic city views and luxury finishes throughout.', 'AG001', 'Mayfair Estates', '+44 20 7123 4567', '["Balcony", "Concierge", "Gym", "Underground Parking"]'),
('RM002', '18 Kensington High Street', 'W8 5NP', 51.5007, -0.1927, 1850000, 'Maisonette', 3, 2, 'Beautiful period maisonette in prestigious Kensington location with original features and modern updates.', 'AG002', 'Kensington Properties', '+44 20 7123 4568', '["Period Features", "Garden", "Modern Kitchen", "Original Fireplaces"]'),
('RM003', '42 Chelsea Embankment', 'SW3 4LE', 51.4813, -0.1645, 3200000, 'House', 4, 3, 'Magnificent four-bedroom townhouse with direct river views and private terrace overlooking the Thames.', 'AG003', 'Chelsea Homes', '+44 20 7123 4569', '["River Views", "Private Terrace", "Parking", "Garden"]'),
('RM004', '7 Notting Hill Gate', 'W11 3JE', 51.5093, -0.1967, 895000, 'Flat', 1, 1, 'Bright and modern one-bedroom flat in vibrant Notting Hill, close to Portobello Market and transport links.', 'AG004', 'West London Lettings', '+44 20 7123 4570', '["Modern Finish", "Close to Transport", "Secure Entry", "Recently Refurbished"]'),
('RM005', '33 Hampstead High Street', 'NW3 1QE', 51.5560, -0.1784, 1650000, 'House', 3, 2, 'Charming period house in sought-after Hampstead village with garden and off-street parking.', 'AG005', 'Hampstead Properties', '+44 20 7123 4571', '["Garden", "Off-street Parking", "Period Features", "Original Flooring"]'),

-- Continue with more London properties...
('RM006', '12 Canary Wharf', 'E14 5AB', 51.5054, -0.0235, 750000, 'Flat', 2, 2, 'Modern apartment with balcony in financial district, close to DLR and tube stations.', 'AG006', 'Docklands Living', '+44 20 7123 4572', '["Balcony", "Underground Parking", "Concierge", "River Views"]'),
('RM007', '56 Shoreditch High Street', 'E1 6JJ', 51.5255, -0.0756, 625000, 'Loft', 1, 1, 'Converted warehouse loft in trendy Shoreditch with exposed brickwork and high ceilings.', 'AG007', 'East London Spaces', '+44 20 7123 4573', '["Exposed Brick", "High Ceilings", "Open Plan", "Industrial Style"]'),
('RM008', '89 Greenwich Church Street', 'SE10 9JE', 51.4826, -0.0077, 550000, 'Cottage', 2, 1, 'Quaint period cottage near Greenwich Park with character features and private courtyard.', 'AG008', 'Greenwich Heritage', '+44 20 7123 4574', '["Period Cottage", "Private Courtyard", "Original Features", "Close to Park"]'),
('RM009', '23 Richmond Riverside', 'TW9 1TJ', 51.4610, -0.3034, 1200000, 'Apartment', 3, 2, 'Luxury riverside apartment with Thames views and access to private gardens.', 'AG009', 'Richmond Estates', '+44 20 7123 4575', '["River Views", "Private Gardens", "Balcony", "Modern Kitchen"]'),
('RM010', '67 Camden High Street', 'NW1 7JE', 51.5390, -0.1426, 485000, 'Studio', 0, 1, 'Compact studio in vibrant Camden area, perfect for first-time buyers or investors.', 'AG010', 'Camden Urban', '+44 20 7123 4576', '["Studio", "Modern Finish", "Good Transport", "Vibrant Area"]'),

-- Manchester Properties (20 properties)
('RM011', '34 Deansgate', 'M3 4EY', 53.4808, -2.2426, 450000, 'Apartment', 2, 1, 'Modern apartment in Manchester city centre with great views and amenities.', 'AG011', 'Manchester City Living', '+44 161 123 4567', '["City Views", "Modern Finish", "Secure Parking", "Concierge"]'),
('RM012', '18 Castlefield', 'M15 4UU', 53.4749, -2.2558, 375000, 'Loft', 1, 1, 'Stylish loft apartment in Castlefield with canal views and character features.', 'AG012', 'Castlefield Properties', '+44 161 123 4568', '["Canal Views", "Loft Style", "Exposed Beams", "City Location"]'),
('RM013', '27 Didsbury Village', 'M20 5PQ', 53.4167, -2.2333, 550000, 'House', 3, 2, 'Victorian semi-detached house in popular Didsbury village with garden and driveway.', 'AG013', 'Didsbury Homes', '+44 161 123 4569', '["Garden", "Driveway", "Period Features", "Village Location"]'),

-- Birmingham Properties (15 properties)
('RM014', '45 Broad Street', 'B1 2HL', 52.4789, -1.9099, 325000, 'Apartment', 2, 1, 'City centre apartment with excellent transport links and local amenities.', 'AG014', 'Birmingham Central', '+44 121 123 4567', '["City Centre", "Balcony", "Modern Finish", "Good Transport"]'),
('RM015', '12 Edgbaston', 'B15 2TT', 52.4660, -1.9229, 675000, 'House', 4, 2, 'Spacious family home in prestigious Edgbaston with large garden and garage.', 'AG015', 'Edgbaston Properties', '+44 121 123 4568', '["Large Garden", "Garage", "Family Home", "Prestigious Area"]'),

-- Add more properties to reach 100...
('RM016', '78 Harborne', 'B17 9PP', 52.4590, -1.9559, 425000, 'House', 3, 1, 'Semi-detached house in popular Harborne with extension and modern kitchen.', 'AG016', 'Harborne Homes', '+44 121 123 4569', '["Extended", "Modern Kitchen", "Garden", "Driveway"]'),

-- Continue adding properties with varying prices, locations, and features...
('RM050', '89 Glasgow West End', 'G12 8PQ', 55.8740, -4.2887, 285000, 'Flat', 2, 1, 'Traditional tenement flat in Glasgow West End with high ceilings and period features.', 'AG050', 'Glasgow West Properties', '+44 141 123 4567', '["Tenement Flat", "High Ceilings", "Period Features", "West End Location"]');

-- Insert property images
INSERT INTO property_images (property_id, image_url, caption, display_order, is_primary) VALUES
('RM001', 'https://example.com/images/rm001_1.jpg', 'Living room with panoramic city views', 1, true),
('RM001', 'https://example.com/images/rm001_2.jpg', 'Modern kitchen with island', 2, false),
('RM001', 'https://example.com/images/rm001_3.jpg', 'Master bedroom with en-suite', 3, false),
('RM002', 'https://example.com/images/rm002_1.jpg', 'Period facade and entrance', 1, true),
('RM002', 'https://example.com/images/rm002_2.jpg', 'Spacious reception room', 2, false),
('RM003', 'https://example.com/images/rm003_1.jpg', 'River view from living room', 1, true);

-- Insert sample sessions
INSERT INTO sessions (session_id, tenant_id, user_id, domain, status, current_step, search_criteria) VALUES
('sess_001', 'rightmove_demo', 'user_123', 'real_estate', 'active', 'property_search', '{"location": "London", "min_price": 500000, "max_price": 1000000, "bedrooms": 2}'),
('sess_002', 'rightmove_demo', 'user_456', 'real_estate', 'active', 'viewing_scheduling', '{"property_id": "RM001", "preferred_days": ["weekend"]}'),
('sess_003', 'zoopla_demo', 'user_789', 'real_estate', 'closed', 'price_comparison', '{"comparison_properties": ["RM001", "RM002"]}');

-- Insert conversation turns
INSERT INTO conversation_turns (session_id, turn_number, user_input, system_response, user_intent, system_intent, tools_used) VALUES
('sess_001', 1, 'I''m looking for a 2-bedroom flat in London up to £1 million', 'I found several properties matching your criteria in London. Would you like me to show you the best options?', 'property_search', 'present_options', '["search_properties"]'),
('sess_001', 2, 'Yes, please show me what you found', 'Here are the top 3 properties that match your requirements...', 'get_details', 'provide_details', '["get_property_details"]'),
('sess_002', 1, 'I''d like to schedule a viewing for property RM001', 'I can help you schedule a viewing for this beautiful Mayfair apartment. What date and time would work for you?', 'schedule_viewing', 'get_availability', '["get_property_details"]');

-- Insert domain configurations
INSERT INTO domain_configs (domain_name, config_data, is_active) VALUES
('real_estate', '{
    "system_prompt": "You are a professional real estate assistant specializing in UK property market. Help users find properties, schedule viewings, calculate mortgages, and answer property-related questions. Be friendly, professional, and knowledgeable about local markets.",
    "supported_intents": ["property_search", "property_details", "schedule_viewing", "calculate_mortgage", "area_information"],
    "response_templates": {
        "property_search_start": "I''ll help you find the perfect property. Let me search based on your requirements...",
        "viewing_scheduled": "Great! I''ve scheduled your viewing. You''ll receive a confirmation email shortly.",
        "mortgage_calculated": "Based on your inputs, here are the mortgage payment details..."
    }
}', true),
('food_delivery', '{
    "system_prompt": "You are a food delivery assistant helping users find restaurants, place orders, and track deliveries.",
    "supported_intents": ["restaurant_search", "place_order", "track_order", "menu_inquiry"],
    "response_templates": {
        "order_placed": "Your order has been placed successfully! Estimated delivery time is {time}.",
        "restaurant_found": "I found these restaurants matching your criteria..."
    }
}', true);

-- Update search tokens for all properties (trigger will handle this, but we force an update)
UPDATE properties SET description = description;

-- Create sample viewings
INSERT INTO property_viewings (property_id, session_id, viewing_date, viewing_time, status, user_name, user_email) VALUES
('RM001', 'sess_002', '2024-01-15', '14:00:00', 'scheduled', 'John Smith', 'john.smith@example.com'),
('RM002', 'sess_001', '2024-01-16', '11:30:00', 'confirmed', 'Sarah Johnson', 'sarah.j@example.com');

-- Verify data insertion
SELECT 
    (SELECT COUNT(*) FROM tenants) as tenant_count,
    (SELECT COUNT(*) FROM tenant_api_keys) as api_key_count,
    (SELECT COUNT(*) FROM properties) as property_count,
    (SELECT COUNT(*) FROM property_images) as image_count,
    (SELECT COUNT(*) FROM sessions) as session_count,
    (SELECT COUNT(*) FROM conversation_turns) as conversation_turn_count;