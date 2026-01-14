import logging
import json
import sys
from typing import Any, Dict

class JSONFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        log_record: Dict[str, Any] = {
            "ts": self.formatTime(record, self.datefmt),
            "level": record.levelname,
            "message": record.getMessage(),
            "logger": record.name,
            "module": record.module,
        }
        
        # Merge extra attributes (e.g., structured info)
        if hasattr(record, "props"):
            log_record.update(record.props)  # type: ignore

        if record.exc_info:
            log_record["exc_info"] = self.formatException(record.exc_info)

        return json.dumps(log_record)

def setup_logging(log_level: str):
    root_logger = logging.getLogger()
    root_logger.setLevel(log_level.upper())
    
    # Remove existing handlers to avoid duplication / wrong format
    for handler in root_logger.handlers:
        root_logger.removeHandler(handler)
        
    handler = logging.StreamHandler(sys.stdout)
    formatter = JSONFormatter(datefmt="%Y-%m-%dT%H:%M:%SZ")
    handler.setFormatter(formatter)
    root_logger.addHandler(handler)
    
    # Quiet down some noisy loggers
    logging.getLogger("uvicorn.access").disabled = True # We will do our own access logging
