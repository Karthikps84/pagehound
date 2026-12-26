"""Stand-in models: no keys, no network, same answers every run."""
import hashlib
import re

from langchain_core.embeddings import Embeddings
from langchain_core.language_models.fake_chat_models import FakeListChatModel
from langchain_core.messages import AIMessageChunk
from langchain_core.outputs import ChatGenerationChunk


class WordEmbeddings(Embeddings):
    """Texts that share words get similar vectors."""

    def embed_query(self, text):
        vector = [0.0] * 256
        for word in re.findall(r"[a-z0-9]+", text.lower()):
            vector[int(hashlib.md5(word.encode()).hexdigest(), 16) % 256] += 1.0
        length = sum(v * v for v in vector) ** 0.5 or 1.0
        return [v / length for v in vector]

    def embed_documents(self, texts):
        return [self.embed_query(t) for t in texts]


class CitingModel(FakeListChatModel):
    """Quotes the first passage it was given and cites it."""

    def _call(self, messages, *args, **kwargs):
        found = re.search(r"<documents>\n\[(.+?) p\.(\S+?)\] (.+)", messages[-1].content)
        if not found:
            return "qa"
        name, page, line = found.groups()
        return f"The document says: {line.strip()} [{name} p.{page}]"

    def _stream(self, messages, *args, **kwargs):
        for word in re.split(r"(?<= )", self._call(messages)):
            yield ChatGenerationChunk(message=AIMessageChunk(content=word))
