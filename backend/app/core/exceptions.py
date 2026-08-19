class PipelineError(Exception): pass
class StepExecutionError(PipelineError): pass
class TraceStorageError(Exception): pass
class ModelProviderError(PipelineError): pass
class MissingGroqAPIKey(ModelProviderError): pass
class GroqAPIError(ModelProviderError): pass
class MalformedLLMResponse(ModelProviderError): pass
class InvalidLLMOutput(ModelProviderError): pass
