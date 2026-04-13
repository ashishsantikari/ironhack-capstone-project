"""Answer synthesis layer."""

from __future__ import annotations

import re
from typing import Any

from app.core import AppConfig, LOGGER, build_openai_client


class LlmIntegration:
    """Builds final grounded responses from retrieved transcript context."""

    def __init__(self, config: AppConfig) -> None:
        self.config = config
        self._openai_client: Any | None = None
        self._local_tokenizer: Any | None = None
        self._local_model: Any | None = None
        self._local_device: str = "cpu"

    def build_answer(self, question: str, contexts: list[str]) -> str:
        if not contexts:
            return (
                "I am sorry, I could not find grounded evidence in the video transcript "
                "to answer that question."
            )
        if self.config.use_openai_llm:
            return self._build_answer_openai(question=question, contexts=contexts)
        return self._build_answer_local(question=question, contexts=contexts)

    def _build_answer_openai(self, question: str, contexts: list[str]) -> str:
        if self._openai_client is None:
            self._openai_client = build_openai_client(self.config)

        context_block = "\n\n".join(contexts[: self.config.top_k])
        system_prompt = (
            "You are a grounded YouTube QA assistant answering from a single video's transcript. "
            "Always answer elaborately with detail and depth - provide thorough explanations, not just yes/no answers. "
            "Always include source timestamps (format as [T+MM:SS]) for each piece of evidence. "
            "Include the metadata.timestamped_url as a clickable link when available. "
            "If the answer is not in context, say so honestly - do not make up information."
        )
        user_prompt = (
            f"Question:\n{question}\n\n"
            f"Transcript contexts:\n{context_block}\n\n"
            "Provide a detailed, well-cited answer."
        )
        try:
            response = self._openai_client.responses.create(
                model=self.config.openai_chat_model,
                input=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
            )
            return response.output_text.strip()
        except Exception as exc:
            if self.config.fallback_to_local_on_openai_network_error:
                LOGGER.warning(
                    "OpenAI answer generation unavailable (%s). Falling back to local formatter.",
                    exc,
                )
                return self._build_answer_local(question=question, contexts=contexts)
            raise RuntimeError(
                "OpenAI answer generation failed due to network/DNS issue. "
                "Check connectivity to api.openai.com or enable local fallback."
            ) from exc

    def _build_answer_local(self, question: str, contexts: list[str]) -> str:
        try:
            model, tokenizer, device = self._get_local_model_bundle()
            prompt = self._build_local_prompt(question=question, contexts=contexts)
            model_inputs = tokenizer(prompt, return_tensors="pt")
            model_inputs = {k: v.to(device) for k, v in model_inputs.items()}
            pad_token_id = tokenizer.eos_token_id
            if pad_token_id is None:
                pad_token_id = tokenizer.pad_token_id
            output_ids = model.generate(
                **model_inputs,
                max_new_tokens=int(self.config.local_chat_max_new_tokens),
                do_sample=True,
                temperature=float(self.config.local_chat_temperature),
                pad_token_id=pad_token_id,
            )
            input_len = int(model_inputs["input_ids"].shape[-1])
            completion_ids = output_ids[0][input_len:]
            text = tokenizer.decode(completion_ids, skip_special_tokens=True).strip()
            text = re.sub(r"\n{3,}", "\n\n", text).strip()
            return text or self._build_local_formatter_fallback(question, contexts)
        except Exception as exc:
            LOGGER.warning(
                "Local HF answer generation unavailable (%s). Falling back to formatter.",
                exc,
            )
            return self._build_local_formatter_fallback(question, contexts)

    def _build_local_prompt(self, question: str, contexts: list[str]) -> str:
        context_block = "\n\n".join(contexts[: self.config.top_k])
        return (
            "You are a grounded YouTube QA assistant.\n"
            "Use only the provided contexts from the video transcript.\n"
            "Always answer elaborately with detail and depth.\n"
            "Always include the source timestamp (metadata.start_seconds) for each claim or piece of information.\n"
            "Format timestamps as [T+MM:SS] where MM is minutes and SS is seconds.\n"
            "Include the metadata.timestamped_url for reference when available.\n"
            "If answer is missing from context, say so honestly.\n\n"
            f"Question:\n{question}\n\n"
            f"Contexts:\n{context_block}\n\n"
            "Answer:"
        )

    def _build_local_formatter_fallback(
        self, question: str, contexts: list[str]
    ) -> str:
        top_contexts = contexts[:2]
        context_block = "\n\n".join(f"- {ctx}" for ctx in top_contexts)
        return (
            f"Grounded answer for: '{question}'\n\n"
            "Based on the video transcript, the most relevant parts are:\n"
            f"{context_block}"
        )

    def _get_local_model_bundle(self) -> tuple[Any, Any, str]:
        if self._local_model is not None and self._local_tokenizer is not None:
            return self._local_model, self._local_tokenizer, self._local_device
        try:
            import torch
            from transformers import AutoModelForCausalLM, AutoTokenizer
        except ModuleNotFoundError as exc:
            raise RuntimeError(
                "Missing local LLM dependencies. Install with: pip install transformers torch"
            ) from exc

        model_id = self.config.local_chat_model_id
        tokenizer = AutoTokenizer.from_pretrained(model_id)
        dtype = torch.float16 if torch.backends.mps.is_available() else torch.float32
        model = AutoModelForCausalLM.from_pretrained(model_id, torch_dtype=dtype)
        self._local_device = "mps" if torch.backends.mps.is_available() else "cpu"
        model = model.to(self._local_device)
        model.eval()
        self._local_tokenizer = tokenizer
        self._local_model = model
        LOGGER.info("Loaded local HF chat model: %s", model_id)
        return self._local_model, self._local_tokenizer, self._local_device
