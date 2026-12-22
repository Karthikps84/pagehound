import time

from langchain_core.output_parsers import StrOutputParser

from agents.base import BaseAgent
from agents.longdoc import WholeFileReader
from agents.retrieval import RetrievalAgent
from orchestration.model_router import RoutedChain, TaskModelRouter
from prompts.prompt_library import COMPARE_PROMPT
import config


class ComparisonAgent(BaseAgent):
    """Compares two or more documents (or tables/reports within them)."""

    def __init__(self, fast_llm, primary_llm, model_router: TaskModelRouter, retrieval_agent: RetrievalAgent):
        super().__init__()
        chain_fast = COMPARE_PROMPT | fast_llm | StrOutputParser()
        chain_primary = COMPARE_PROMPT | primary_llm | StrOutputParser()
        self.chain = RoutedChain(model_router, "compare", {"fast": chain_fast, "primary": chain_primary})
        self.retrieval_agent = retrieval_agent
        self.reader = WholeFileReader(fast_llm, primary_llm, model_router, "compare")

    def build_context(self, question: str, target_files: list) -> str:
        """Every file in full, or condensed in order (with the comparison as the focus) if too long for one prompt."""
        context, _ = self.reader.context_for(
            target_files, self.retrieval_agent.fetch_file_chunks, question, config.COMPARE_CONTEXT_CHARS,
            "(not enough distinct files found to compare)",
        )
        return context

    def compare(self, question: str, target_files: list) -> dict:
        context = self.build_context(question, target_files)

        start = time.time()
        answer = self.chain.invoke({"context": context, "question": question})
        self.logger.info(f"Compare generation: {time.time() - start:.2f}s")

        return {"answer": answer, "sources": target_files, "route": "compare", "context": context}

    def stream(self, question: str, target_files: list):
        context = self.build_context(question, target_files)
        yield from self.chain.stream({"context": context, "question": question})
