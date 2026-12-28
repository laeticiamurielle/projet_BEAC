"""Fabrique de LLM : changer de fournisseur sans toucher au reste du code."""

from langchain_core.language_models import BaseChatModel
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage

from src.config import Settings


class ExtractiveFakeLLM(GenericFakeChatModel):
    """LLM factice (tests/démo hors-ligne) : renvoie le début du premier extrait du contexte."""

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):  # type: ignore[override]
        from langchain_core.outputs import ChatGeneration, ChatResult

        prompt = str(messages[-1].content)
        context = prompt.split("CONTEXTE / CONTEXT:", 1)[-1].split("HISTORIQUE", 1)[0].strip()
        first = context.split("\n---\n")[0]
        body = first.split("\n", 1)[-1][:400]
        title = first.split("\n", 1)[0].strip("[] ")
        text = f"(mode démo) {body} [{title}]"
        return ChatResult(generations=[ChatGeneration(message=AIMessage(content=text))])


def build_llm(settings: Settings) -> BaseChatModel:
    p = settings.llm_provider
    if p == "fake":
        return ExtractiveFakeLLM(messages=iter([]))
    if p == "openai":
        from langchain_openai import ChatOpenAI

        return ChatOpenAI(
            model=settings.llm_model or "gpt-4o-mini", temperature=settings.llm_temperature
        )
    if p == "anthropic":
        from langchain_anthropic import ChatAnthropic

        return ChatAnthropic(
            model=settings.llm_model or "claude-sonnet-5-5", temperature=settings.llm_temperature
        )
    if p == "ollama":
        from langchain_ollama import ChatOllama

        return ChatOllama(
            model=settings.llm_model or "llama3.1",
            base_url=settings.ollama_base_url,
            num_ctx=settings.ollama_num_ctx,
            temperature=settings.llm_temperature,
        )
    raise ValueError(f"LLM_PROVIDER inconnu : {p}")
