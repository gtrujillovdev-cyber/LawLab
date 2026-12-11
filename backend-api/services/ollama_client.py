"""Cliente mínimo de Ollama por HTTP, sin LangChain.

El porqué: LangChain community está deprecado y arrastra dependencias
pesadas que impiden montar un entorno ligero de tests. Ollama expone una
API HTTP sencilla; hablar con ella directamente es menos código y menos
riesgo. Interfaz compatible con el uso anterior: ainvoke() y stream().
"""
from dataclasses import dataclass
from typing import Iterable, Iterator, List, Union

import httpx


@dataclass
class SystemMessage:
    content: str


@dataclass
class HumanMessage:
    content: str


Message = Union[SystemMessage, HumanMessage]


@dataclass
class _Response:
    content: str


def _to_payload(messages: Iterable[Message]) -> List[dict]:
    payload = []
    for msg in messages:
        role = "system" if isinstance(msg, SystemMessage) else "user"
        payload.append({"role": role, "content": msg.content})
    return payload


class ChatOllama:
    def __init__(self, base_url: str, model: str, temperature: float = 0.2, format: str | None = None):
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.temperature = temperature
        self.format = format

    def _body(self, messages, stream: bool) -> dict:
        body = {
            "model": self.model,
            "messages": _to_payload(messages),
            "stream": stream,
            "options": {"temperature": self.temperature},
        }
        if self.format:
            body["format"] = self.format
        return body

    async def ainvoke(self, messages: Iterable[Message]) -> _Response:
        async with httpx.AsyncClient(timeout=600) as client:
            res = await client.post(f"{self.base_url}/api/chat", json=self._body(messages, False))
            res.raise_for_status()
            return _Response(content=res.json()["message"]["content"])

    def stream(self, messages: Iterable[Message]) -> Iterator[_Response]:
        with httpx.Client(timeout=600) as client:
            with client.stream("POST", f"{self.base_url}/api/chat", json=self._body(messages, True)) as res:
                res.raise_for_status()
                for line in res.iter_lines():
                    if not line:
                        continue
                    import json

                    data = json.loads(line)
                    content = data.get("message", {}).get("content", "")
                    if content:
                        yield _Response(content=content)
