from sqlalchemy import Column, String, DateTime, Text, JSON, Integer, Boolean, ForeignKey
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.sql import func
from sqlalchemy.dialects.postgresql import UUID
import uuid


Base = declarative_base()


class Session(Base):
    """Conversation session model with Rightmove-style tracking"""
    __tablename__ = "sessions"
    
    session_id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    tenant_id = Column(String(50), nullable=False, index=True)
    user_id = Column(String(50), nullable=True, index=True)
    domain = Column(String(50), nullable=False)
    status = Column(String(20), default="active")
    
    # Rightmove-style conversation flow tracking
    current_step = Column(String(50), default="initial")
    completed_steps = Column(JSON, default=list)
    
    # Conversation context and history
    conversation_history = Column(JSON, default=list)
    extracted_data = Column(JSON, default=dict)
    
    # Rightmove-style property data
    property_data = Column(JSON, default=dict)
    search_criteria = Column(JSON, default=dict)
    user_preferences = Column(JSON, default=dict)
    
    # Session metadata
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())
    expires_at = Column(DateTime(timezone=True))
    
    # Session analytics fields
    total_turns = Column(Integer, default=0)
    error_count = Column(Integer, default=0)
    success_rate = Column(Integer, default=100)  # Percentage
    
    def to_dict(self) -> dict:
        """Convert session to dictionary"""
        return {
            "session_id": self.session_id,
            "tenant_id": self.tenant_id,
            "user_id": self.user_id,
            "domain": self.domain,
            "status": self.status,
            "current_step": self.current_step,
            "completed_steps": self.completed_steps,
            "extracted_data": self.extracted_data,
            "property_data": self.property_data,
            "search_criteria": self.search_criteria,
            "user_preferences": self.user_preferences,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
            "expires_at": self.expires_at.isoformat() if self.expires_at else None,
            "total_turns": self.total_turns,
            "error_count": self.error_count,
            "success_rate": self.success_rate
        }
    
    def update_extracted_data(self, new_data: dict):
        """Update extracted data with new information"""
        if not self.extracted_data:
            self.extracted_data = {}
        
        self.extracted_data.update(new_data)
    
    def add_completed_step(self, step: str):
        """Add a completed step to the session"""
        if not self.completed_steps:
            self.completed_steps = []
        
        if step not in self.completed_steps:
            self.completed_steps.append(step)
    
    def is_step_completed(self, step: str) -> bool:
        """Check if a step has been completed"""
        return step in (self.completed_steps or [])
    
    def get_conversation_summary(self) -> dict:
        """Get a summary of the conversation"""
        return {
            "session_id": self.session_id,
            "domain": self.domain,
            "current_step": self.current_step,
            "completed_steps": self.completed_steps,
            "total_turns": self.total_turns,
            "success_rate": self.success_rate,
            "extracted_data_summary": self._summarize_extracted_data()
        }
    
    def _summarize_extracted_data(self) -> dict:
        """Create a summary of extracted data"""
        if not self.extracted_data:
            return {}
        
        summary = {}
        for key, value in self.extracted_data.items():
            if isinstance(value, (str, int, float, bool)):
                summary[key] = value
            elif isinstance(value, list):
                summary[key] = f"List with {len(value)} items"
            elif isinstance(value, dict):
                summary[key] = f"Object with {len(value)} fields"
            else:
                summary[key] = str(type(value))
        
        return summary


class ConversationTurn(Base):
    """Individual conversation turn model with detailed tracking"""
    __tablename__ = "conversation_turns"
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    session_id = Column(String(36), ForeignKey('sessions.session_id'), nullable=False, index=True)
    turn_number = Column(Integer, nullable=False)
    
    # User input details
    user_input = Column(Text, nullable=False)
    user_intent = Column(String(100))
    user_entities = Column(JSON)
    user_sentiment = Column(String(20))  # positive, negative, neutral
    
    # System response details
    system_response = Column(Text, nullable=False)
    system_intent = Column(String(100))
    tools_used = Column(JSON)
    response_quality = Column(Integer)  # 1-5 scale
    
    # Processing metadata
    timestamp = Column(DateTime(timezone=True), server_default=func.now())
    processing_time = Column(Integer)  # milliseconds
    model_used = Column(String(50))
    tokens_used = Column(Integer)
    
    # Rightmove-style domain-specific fields
    property_references = Column(JSON)
    location_data = Column(JSON)
    price_mentions = Column(JSON)
    booking_references = Column(JSON)
    
    # Error tracking
    error_type = Column(String(50))
    error_message = Column(Text)
    
    def to_dict(self) -> dict:
        """Convert conversation turn to dictionary"""
        return {
            "id": self.id,
            "session_id": self.session_id,
            "turn_number": self.turn_number,
            "user_input": self.user_input,
            "user_intent": self.user_intent,
            "user_entities": self.user_entities,
            "user_sentiment": self.user_sentiment,
            "system_response": self.system_response,
            "system_intent": self.system_intent,
            "tools_used": self.tools_used,
            "response_quality": self.response_quality,
            "timestamp": self.timestamp.isoformat() if self.timestamp else None,
            "processing_time": self.processing_time,
            "model_used": self.model_used,
            "tokens_used": self.tokens_used,
            "property_references": self.property_references,
            "location_data": self.location_data,
            "price_mentions": self.price_mentions,
            "booking_references": self.booking_references,
            "error_type": self.error_type,
            "error_message": self.error_message
        }
    
    def calculate_processing_time(self, start_time: float):
        """Calculate processing time from start timestamp"""
        import time
        self.processing_time = int((time.time() - start_time) * 1000)
    
    def add_tool_used(self, tool_name: str, tool_result: dict = None):
        """Add a tool to the tools used list"""
        if not self.tools_used:
            self.tools_used = []
        
        tool_record = {"name": tool_name}
        if tool_result:
            tool_record["result"] = tool_result
        
        self.tools_used.append(tool_record)
    
    def add_property_reference(self, property_id: str, property_data: dict = None):
        """Add a property reference"""
        if not self.property_references:
            self.property_references = []
        
        reference = {"property_id": property_id}
        if property_data:
            reference.update(property_data)
        
        self.property_references.append(reference)


class SessionAnalytics(Base):
    """Session analytics data model"""
    __tablename__ = "session_analytics"
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    session_id = Column(String(36), ForeignKey('sessions.session_id'), nullable=False, index=True)
    tenant_id = Column(String(50), nullable=False, index=True)
    
    # Duration and timing
    duration_seconds = Column(Integer, nullable=False)
    start_time = Column(DateTime(timezone=True))
    end_time = Column(DateTime(timezone=True))
    
    # Conversation metrics
    turn_count = Column(Integer, nullable=False)
    average_turn_duration = Column(Integer)  # milliseconds
    domains_used = Column(JSON)  # List of domains used in session
    
    # Tool usage
    tools_used = Column(JSON)
    tool_success_rate = Column(Integer)  # Percentage
    
    # Quality metrics
    success_rate = Column(Integer)  # Percentage
    user_satisfaction = Column(Integer)  # 1-5 scale
    error_count = Column(Integer, default=0)
    
    # Domain-specific metrics
    property_searches = Column(Integer, default=0)
    viewings_scheduled = Column(Integer, default=0)
    orders_placed = Column(Integer, default=0)
    
    # Analysis metadata
    analyzed_at = Column(DateTime(timezone=True), server_default=func.now())
    
    def to_dict(self) -> dict:
        """Convert analytics to dictionary"""
        return {
            "id": self.id,
            "session_id": self.session_id,
            "tenant_id": self.tenant_id,
            "duration_seconds": self.duration_seconds,
            "start_time": self.start_time.isoformat() if self.start_time else None,
            "end_time": self.end_time.isoformat() if self.end_time else None,
            "turn_count": self.turn_count,
            "average_turn_duration": self.average_turn_duration,
            "domains_used": self.domains_used,
            "tools_used": self.tools_used,
            "tool_success_rate": self.tool_success_rate,
            "success_rate": self.success_rate,
            "user_satisfaction": self.user_satisfaction,
            "error_count": self.error_count,
            "property_searches": self.property_searches,
            "viewings_scheduled": self.viewings_scheduled,
            "orders_placed": self.orders_placed,
            "analyzed_at": self.analyzed_at.isoformat() if self.analyzed_at else None
        }
    
    def calculate_metrics(self, session: Session, turns: list):
        """Calculate analytics metrics from session and turns"""
        self.turn_count = len(turns)
        self.duration_seconds = self._calculate_duration()
        self.average_turn_duration = self._calculate_avg_turn_duration(turns)
        self.success_rate = session.success_rate
        self.error_count = session.error_count
        
        # Extract domains and tools used
        self.domains_used = [session.domain]
        self.tools_used = self._extract_tools_used(turns)
        self.tool_success_rate = self._calculate_tool_success_rate(turns)
        
        # Domain-specific counts
        self._calculate_domain_metrics(session, turns)
    
    def _calculate_duration(self) -> int:
        """Calculate session duration in seconds"""
        if self.start_time and self.end_time:
            return int((self.end_time - self.start_time).total_seconds())
        return 0
    
    def _calculate_avg_turn_duration(self, turns: list) -> int:
        """Calculate average turn processing time"""
        if not turns:
            return 0
        
        total_time = sum(turn.processing_time or 0 for turn in turns)
        return total_time // len(turns)
    
    def _extract_tools_used(self, turns: list) -> list:
        """Extract unique tools used in session"""
        tools = set()
        for turn in turns:
            if turn.tools_used:
                for tool in turn.tools_used:
                    if isinstance(tool, dict) and "name" in tool:
                        tools.add(tool["name"])
                    elif isinstance(tool, str):
                        tools.add(tool)
        return list(tools)
    
    def _calculate_tool_success_rate(self, turns: list) -> int:
        """Calculate tool success rate"""
        if not turns:
            return 100
        
        successful_tools = 0
        total_tools = 0
        
        for turn in turns:
            if turn.tools_used:
                total_tools += len(turn.tools_used)
                # Assume tools are successful if no error in turn
                if not turn.error_type:
                    successful_tools += len(turn.tools_used)
        
        return int((successful_tools / total_tools) * 100) if total_tools > 0 else 100
    
    def _calculate_domain_metrics(self, session: Session, turns: list):
        """Calculate domain-specific metrics"""
        domain = session.domain
        
        if domain == "real_estate":
            self.property_searches = len([t for t in turns if t.user_intent == "property_search"])
            self.viewings_scheduled = len([t for t in turns if t.user_intent == "schedule_viewing"])
        
        elif domain == "food_delivery":
            self.orders_placed = len([t for t in turns if t.user_intent == "place_order"])