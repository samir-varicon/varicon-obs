import logging
import time
from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import ConsoleSpanExporter, SimpleSpanProcessor
from opentelemetry._logs import set_logger_provider
from opentelemetry.sdk._logs import LoggerProvider, LoggingHandler
from opentelemetry.sdk._logs.export import ConsoleLogExporter, SimpleLogRecordProcessor

# Import the custom processor
from varicon_observability.log_processor import TraceContextLogProcessor
from varicon_observability.trace_filter import TraceContextFilter

def setup_otel():
    # Setup Tracing
    trace.set_tracer_provider(TracerProvider())
    tracer_provider = trace.get_tracer_provider()
    tracer_provider.add_span_processor(SimpleSpanProcessor(ConsoleSpanExporter()))

    # Setup Logging
    logger_provider = LoggerProvider()
    
    # Add ConsoleLogExporter to see output
    console_exporter = ConsoleLogExporter()
    logger_provider.add_log_record_processor(SimpleLogRecordProcessor(console_exporter))

    # Add Custom TraceContextLogProcessor
    trace_processor = TraceContextLogProcessor()
    logger_provider.add_log_record_processor(trace_processor)

    set_logger_provider(logger_provider)
    
    return logger_provider

def main():
    logger_provider = setup_otel()
    
    # Configure Python logging
    logging.basicConfig(level=logging.INFO)
    root_logger = logging.getLogger()
    
    # Remove existing handlers
    root_logger.handlers = []
    
    # Add OTel LoggingHandler
    otel_handler = LoggingHandler(logger_provider=logger_provider)
    root_logger.addHandler(otel_handler)
    
    # Add Filter if needed (but LoggingHandler should use context internally)
    # root_logger.addFilter(TraceContextFilter()) # Uncomment if needed
    
    tracer = trace.get_tracer(__name__)
    logger = logging.getLogger(__name__)

    print("--- Starting Reproduction ---")

    # 1. Log without span
    logger.info("Log outside span")

    # 2. Log with span
    with tracer.start_as_current_span("parent_span") as span:
        ctx = span.get_span_context()
        print(f"Parent Span ID: {format(ctx.span_id, '016x')}")
        print(f"Parent Trace ID: {format(ctx.trace_id, '032x')}")
        
        logger.info("Log inside parent span")
        
        with tracer.start_as_current_span("child_span") as child_span:
            ctx_child = child_span.get_span_context()
            print(f"Child Span ID: {format(ctx_child.span_id, '016x')}")
            
            logger.info("Log inside child span")
            
    # 3. Log after span
    logger.info("Log after span")

if __name__ == "__main__":
    main()
