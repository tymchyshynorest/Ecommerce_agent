import logging
import time
import asyncio
from typing import Dict, Any, Optional, Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from data.stores.redis_store import RedisStore
from utils.error_handler import ServiceError


logger = logging.getLogger(__name__)


@dataclass
class MetricPoint:
    """Single metric data point"""
    name: str
    value: float
    timestamp: datetime
    tags: Dict[str, str]
    type: str  # counter, gauge, histogram, timer


class MetricsCollector:
    """
    Metrics collection and aggregation system
    """
    
    def __init__(self, prefix: str = "voice_engine"):
        self.prefix = prefix
        self.logger = logging.getLogger(__name__)
        self._redis = None
        self._metrics_buffer: Dict[str, MetricPoint] = {}
    
    async def _get_redis(self):
        """Lazy initialization of Redis connection"""
        if self._redis is None:
            self._redis = await RedisStore.get_instance()
        return self._redis
    
    def _build_metric_key(self, name: str, tags: Dict[str, str]) -> str:
        """Build metric key with prefix and tags"""
        tag_string = ":".join([f"{k}={v}" for k, v in sorted(tags.items())])
        return f"{self.prefix}:{name}:{tag_string}" if tag_string else f"{self.prefix}:{name}"
    
    async def increment_counter(self, name: str, value: float = 1, tags: Optional[Dict[str, str]] = None):
        """
        Increment a counter metric
        
        Args:
            name: Metric name
            value: Increment value
            tags: Metric tags for dimensionality
        """
        try:
            redis = await self._get_redis()
            metric_key = self._build_metric_key(name, tags or {})
            
            await redis.incr(metric_key, amount=value)
            
            # Store in buffer for aggregation
            self._metrics_buffer[metric_key] = MetricPoint(
                name=name,
                value=value,
                timestamp=datetime.utcnow(),
                tags=tags or {},
                type="counter"
            )
            
        except Exception as e:
            self.logger.error(f"Failed to increment counter {name}: {str(e)}")
    
    async def set_gauge(self, name: str, value: float, tags: Optional[Dict[str, str]] = None):
        """
        Set a gauge metric value
        
        Args:
            name: Metric name
            value: Gauge value
            tags: Metric tags for dimensionality
        """
        try:
            redis = await self._get_redis()
            metric_key = self._build_metric_key(name, tags or {})
            
            await redis.set(metric_key, str(value))
            
            # Store in buffer
            self._metrics_buffer[metric_key] = MetricPoint(
                name=name,
                value=value,
                timestamp=datetime.utcnow(),
                tags=tags or {},
                type="gauge"
            )
            
        except Exception as e:
            self.logger.error(f"Failed to set gauge {name}: {str(e)}")
    
    async def record_timer(self, name: str, duration: float, tags: Optional[Dict[str, str]] = None):
        """
        Record a timing metric
        
        Args:
            name: Metric name
            duration: Duration in seconds
            tags: Metric tags for dimensionality
        """
        try:
            # Convert to milliseconds for consistency
            duration_ms = duration * 1000
            
            redis = await self._get_redis()
            metric_key = self._build_metric_key(name, tags or {})
            
            # Store timing data
            await redis.set(f"{metric_key}:last", str(duration_ms))
            await redis.incr(f"{metric_key}:count")
            await redis.incr(f"{metric_key}:total", amount=duration_ms)
            
            # Store in buffer
            self._metrics_buffer[metric_key] = MetricPoint(
                name=name,
                value=duration_ms,
                timestamp=datetime.utcnow(),
                tags=tags or {},
                type="timer"
            )
            
        except Exception as e:
            self.logger.error(f"Failed to record timer {name}: {str(e)}")
    
    async def record_histogram(self, name: str, value: float, tags: Optional[Dict[str, str]] = None):
        """
        Record a histogram metric
        
        Args:
            name: Metric name
            value: Histogram value
            tags: Metric tags for dimensionality
        """
        try:
            redis = await self._get_redis()
            metric_key = self._build_metric_key(name, tags or {})
            
            # Store histogram data (simplified implementation)
            await redis.incr(f"{metric_key}:count")
            await redis.incr(f"{metric_key}:sum", amount=value)
            
            # Store min/max
            current_min = await redis.get(f"{metric_key}:min")
            current_max = await redis.get(f"{metric_key}:max")
            
            if current_min is None or value < float(current_min):
                await redis.set(f"{metric_key}:min", str(value))
            
            if current_max is None or value > float(current_max):
                await redis.set(f"{metric_key}:max", str(value))
            
            # Store in buffer
            self._metrics_buffer[metric_key] = MetricPoint(
                name=name,
                value=value,
                timestamp=datetime.utcnow(),
                tags=tags or {},
                type="histogram"
            )
            
        except Exception as e:
            self.logger.error(f"Failed to record histogram {name}: {str(e)}")
    
    def timer(self, name: str, tags: Optional[Dict[str, str]] = None):
        """
        Context manager for timing code execution
        
        Args:
            name: Timer name
            tags: Metric tags
            
        Returns:
            Context manager that records execution time
        """
        class TimerContext:
            def __init__(self, collector, name, tags):
                self.collector = collector
                self.name = name
                self.tags = tags
                self.start_time = None
            
            async def __aenter__(self):
                self.start_time = time.time()
                return self
            
            async def __aexit__(self, exc_type, exc_val, exc_tb):
                if self.start_time is not None:
                    duration = time.time() - self.start_time
                    await self.collector.record_timer(self.name, duration, self.tags)
        
        return TimerContext(self, name, tags)
    
    async def get_metric_value(self, name: str, tags: Optional[Dict[str, str]] = None) -> Optional[float]:
        """
        Get current value of a metric
        
        Args:
            name: Metric name
            tags: Metric tags
            
        Returns:
            Current metric value or None if not found
        """
        try:
            redis = await self._get_redis()
            metric_key = self._build_metric_key(name, tags or {})
            
            value = await redis.get(metric_key)
            return float(value) if value is not None else None
            
        except Exception as e:
            self.logger.error(f"Failed to get metric {name}: {str(e)}")
            return None
    
    async def get_timer_stats(self, name: str, tags: Optional[Dict[str, str]] = None) -> Dict[str, Any]:
        """
        Get timer statistics
        
        Args:
            name: Timer name
            tags: Metric tags
            
        Returns:
            Dictionary with timer statistics
        """
        try:
            redis = await self._get_redis()
            base_key = self._build_metric_key(name, tags or {})
            
            count = await redis.get(f"{base_key}:count")
            total = await redis.get(f"{base_key}:total")
            last = await redis.get(f"{base_key}:last")
            
            if count is None or total is None:
                return {}
            
            count = int(count)
            total = float(total)
            
            return {
                "count": count,
                "total_ms": total,
                "average_ms": total / count if count > 0 else 0,
                "last_ms": float(last) if last else 0
            }
            
        except Exception as e:
            self.logger.error(f"Failed to get timer stats {name}: {str(e)}")
            return {}
    
    async def get_histogram_stats(self, name: str, tags: Optional[Dict[str, str]] = None) -> Dict[str, Any]:
        """
        Get histogram statistics
        
        Args:
            name: Histogram name
            tags: Metric tags
            
        Returns:
            Dictionary with histogram statistics
        """
        try:
            redis = await self._get_redis()
            base_key = self._build_metric_key(name, tags or {})
            
            count = await redis.get(f"{base_key}:count")
            total = await redis.get(f"{base_key}:sum")
            min_val = await redis.get(f"{base_key}:min")
            max_val = await redis.get(f"{base_key}:max")
            
            if count is None:
                return {}
            
            count = int(count)
            
            stats = {
                "count": count,
                "min": float(min_val) if min_val else 0,
                "max": float(max_val) if max_val else 0
            }
            
            if total:
                stats["sum"] = float(total)
                stats["average"] = float(total) / count
            
            return stats
            
        except Exception as e:
            self.logger.error(f"Failed to get histogram stats {name}: {str(e)}")
            return {}
    
    async def flush_metrics(self):
        """Flush buffered metrics to persistent storage"""
        try:
            # This would send metrics to a time-series database or monitoring system
            # For now, we'll just log them
            if self._metrics_buffer:
                self.logger.info(f"Flushing {len(self._metrics_buffer)} metrics")
                
                # Clear buffer after flushing
                self._metrics_buffer.clear()
                
        except Exception as e:
            self.logger.error(f"Failed to flush metrics: {str(e)}")
    
    async def get_system_metrics(self) -> Dict[str, Any]:
        """
        Get system-level metrics
        
        Returns:
            Dictionary with system metrics
        """
        try:
            import psutil
            import platform
            
            # System information
            system_info = {
                "platform": platform.system(),
                "platform_release": platform.release(),
                "platform_version": platform.version(),
                "architecture": platform.machine(),
                "processor": platform.processor(),
            }
            
            # CPU metrics
            cpu_metrics = {
                "cpu_percent": psutil.cpu_percent(interval=1),
                "cpu_count": psutil.cpu_count(),
                "load_average": psutil.getloadavg() if hasattr(psutil, 'getloadavg') else []
            }
            
            # Memory metrics
            memory = psutil.virtual_memory()
            memory_metrics = {
                "total": memory.total,
                "available": memory.available,
                "percent": memory.percent,
                "used": memory.used,
                "free": memory.free
            }
            
            # Disk metrics
            disk = psutil.disk_usage('/')
            disk_metrics = {
                "total": disk.total,
                "used": disk.used,
                "free": disk.free,
                "percent": disk.percent
            }
            
            return {
                "system": system_info,
                "cpu": cpu_metrics,
                "memory": memory_metrics,
                "disk": disk_metrics,
                "timestamp": datetime.utcnow().isoformat()
            }
            
        except Exception as e:
            self.logger.error(f"Failed to get system metrics: {str(e)}")
            return {"error": str(e)}


# Global metrics collector instance
metrics = MetricsCollector()


def track_operation(operation_name: str, tags: Optional[Dict[str, str]] = None):
    """
    Decorator to track operation execution time and success rate
    
    Args:
        operation_name: Name of the operation to track
        tags: Additional tags for the metric
        
    Returns:
        Decorated function
    """
    def decorator(func):
        @wraps(func)
        async def async_wrapper(*args, **kwargs):
            with metrics.timer(f"{operation_name}.duration", tags):
                try:
                    result = await func(*args, **kwargs)
                    await metrics.increment_counter(f"{operation_name}.success", tags=tags)
                    return result
                except Exception as e:
                    await metrics.increment_counter(f"{operation_name}.error", tags=tags)
                    raise
        
        @wraps(func)
        def sync_wrapper(*args, **kwargs):
            with metrics.timer(f"{operation_name}.duration", tags):
                try:
                    result = func(*args, **kwargs)
                    await metrics.increment_counter(f"{operation_name}.success", tags=tags)
                    return result
                except Exception as e:
                    await metrics.increment_counter(f"{operation_name}.error", tags=tags)
                    raise
        
        if asyncio.iscoroutinefunction(func):
            return async_wrapper
        else:
            return sync_wrapper
    
    return decorator