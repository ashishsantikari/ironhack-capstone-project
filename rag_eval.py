"""LangSmith RAG evaluators for the YouTube grounded QA app."""

from __future__ import annotations

import argparse
import os
from dataclasses import dataclass
from typing import Any

from langsmith import Client
from langsmith.evaluation import evaluate
from langsmith.evaluation.llm_evaluator import (
    CategoricalScoreConfig,
    ContinuousScoreConfig,
    LLMEvaluator,
)
from langsmith.schemas import Example, Run

from main import (
    AppConfig,
    AudioDownloader,
    AudioProcessor,
    LlmIntegration,
    RequestProcessor,
    TextEmbeddings,
    VectorDB,
)


@dataclass
class RAGEvalConfig:
    """Configuration for running LangSmith RAG evaluations."""

    dataset_name: str
    experiment_prefix: str = "youtube-rag-eval"
    max_concurrency: int = 1


class RAGEvaluationRunner:
    """Runs LangSmith dataset evaluation against the local RAG app pipeline."""

    def __init__(self, config: RAGEvalConfig) -> None:
        self.config = config
        self.client = Client()
        self.app_config = AppConfig(show_rag_diagnostics_in_chat=False)
        self.processor = self._build_processor()
        self._active_video_url: str | None = None

    def _build_processor(self) -> RequestProcessor:
        downloader = AudioDownloader(config=self.app_config)
        audio_processor = AudioProcessor(config=self.app_config)
        embeddings = TextEmbeddings(config=self.app_config)
        vector_db = VectorDB(config=self.app_config)
        llm = LlmIntegration(config=self.app_config)
        return RequestProcessor(
            config=self.app_config,
            downloader=downloader,
            audio_processor=audio_processor,
            embeddings=embeddings,
            vector_db=vector_db,
            llm=llm,
        )

    def _target(self, inputs: dict[str, Any]) -> dict[str, Any]:
        youtube_url = str(inputs.get("youtube_url", "")).strip()
        question = str(inputs.get("question", "")).strip()
        if not youtube_url:
            raise ValueError("Dataset input must include 'youtube_url'.")
        if not question:
            raise ValueError("Dataset input must include 'question'.")

        if youtube_url != self._active_video_url:
            self.processor.process_video(youtube_url)
            self._active_video_url = youtube_url

        answer = self.processor.process_question(question)
        diagnostics = self.processor.last_rag_diagnostics
        retrieved = self.processor.last_retrieved_items
        grounded = self.processor.last_grounded_items

        return {
            "answer": answer,
            "rag_diagnostics": diagnostics.to_dict() if diagnostics else {},
            "retrieved_count": len(retrieved),
            "grounded_count": len(grounded),
            "retrieval_detected": bool(diagnostics and diagnostics.retrieval_detected),
            "augmentation_detected": bool(diagnostics and diagnostics.augmentation_detected),
            "nearest_fallback_used": bool(diagnostics and diagnostics.nearest_fallback_used),
            "top_score": float(diagnostics.top_score) if diagnostics else 0.0,
            "contexts_used": [str(item.get("text", "")) for item in grounded],
        }

    @staticmethod
    def retrieval_detected_evaluator(run: Run, example: Example) -> dict[str, Any]:
        _ = example
        outputs = run.outputs or {}
        detected = bool(outputs.get("retrieval_detected", False))
        return {
            "key": "retrieval_detected",
            "score": 1.0 if detected else 0.0,
            "comment": "Checks whether any retrieval result was found.",
        }

    @staticmethod
    def augmentation_detected_evaluator(run: Run, example: Example) -> dict[str, Any]:
        outputs = run.outputs or {}
        expected_answerable = bool((example.outputs or {}).get("should_answer", True))
        augmented = bool(outputs.get("augmentation_detected", False))
        passed = augmented if expected_answerable else not augmented
        return {
            "key": "augmentation_expected_match",
            "score": 1.0 if passed else 0.0,
            "comment": (
                "Checks if augmentation behavior matches dataset label 'should_answer'. "
                f"expected_answerable={expected_answerable}, augmented={augmented}"
            ),
        }

    @staticmethod
    def fallback_usage_evaluator(run: Run, example: Example) -> dict[str, Any]:
        _ = example
        outputs = run.outputs or {}
        used = bool(outputs.get("nearest_fallback_used", False))
        return {
            "key": "nearest_fallback_used",
            "score": 1.0 if used else 0.0,
            "comment": "1 means top-1 nearest fallback was used.",
        }

    @staticmethod
    def top_score_evaluator(run: Run, example: Example) -> dict[str, Any]:
        _ = example
        outputs = run.outputs or {}
        score = float(outputs.get("top_score", 0.0))
        return {
            "key": "retrieval_top_score",
            "score": score,
            "comment": "Top retrieval similarity score from vector search.",
        }

    @staticmethod
    def groundedness_llm_evaluator() -> LLMEvaluator:
        return LLMEvaluator(
            model_name=os.getenv("RAG_EVAL_MODEL", "gpt-4o-mini"),
            model_provider="openai",
            prompt_template=[
                (
                    "system",
                    "You are grading grounding quality. Return 'grounded' only if answer is supported by provided contexts.",
                ),
                (
                    "user",
                    "Question: {question}\n\nAnswer: {answer}\n\nRetrieved Contexts:\n{contexts}",
                ),
            ],
            map_variables=lambda run, example: {
                "question": (example.inputs or {}).get("question", ""),
                "answer": (run.outputs or {}).get("answer", ""),
                "contexts": "\n".join((run.outputs or {}).get("contexts_used", [])),
            },
            score_config=CategoricalScoreConfig(
                key="answer_grounded_in_context",
                choices=["grounded", "not_grounded"],
                description="Whether the answer is grounded in retrieved context.",
                include_explanation=True,
            ),
        )

    @staticmethod
    def relevance_llm_evaluator() -> LLMEvaluator:
        return LLMEvaluator(
            model_name=os.getenv("RAG_EVAL_MODEL", "gpt-4o-mini"),
            model_provider="openai",
            prompt_template=[
                ("system", "Score answer relevance to the user question from 0.0 to 1.0."),
                ("user", "Question: {question}\n\nAnswer: {answer}"),
            ],
            map_variables=lambda run, example: {
                "question": (example.inputs or {}).get("question", ""),
                "answer": (run.outputs or {}).get("answer", ""),
            },
            score_config=ContinuousScoreConfig(
                key="answer_relevance",
                min=0.0,
                max=1.0,
                description="How relevant the answer is to the question.",
                include_explanation=True,
            ),
        )

    def run(self) -> None:
        evaluators = [
            self.retrieval_detected_evaluator,
            self.augmentation_detected_evaluator,
            self.fallback_usage_evaluator,
            self.top_score_evaluator,
            self.groundedness_llm_evaluator(),
            self.relevance_llm_evaluator(),
        ]

        evaluate(
            self._target,
            data=self.config.dataset_name,
            evaluators=evaluators,
            experiment_prefix=self.config.experiment_prefix,
            client=self.client,
            max_concurrency=self.config.max_concurrency,
            metadata={
                "eval_type": "rag_quality",
                "pipeline": "youtube_grounded_qa",
            },
            blocking=True,
        )


def parse_args() -> RAGEvalConfig:
    parser = argparse.ArgumentParser(description="Run LangSmith RAG evaluations.")
    parser.add_argument("--dataset", required=True, help="LangSmith dataset name.")
    parser.add_argument(
        "--experiment-prefix",
        default="youtube-rag-eval",
        help="Prefix for LangSmith experiment name.",
    )
    parser.add_argument(
        "--max-concurrency",
        type=int,
        default=1,
        help="Concurrent eval executions.",
    )
    args = parser.parse_args()
    return RAGEvalConfig(
        dataset_name=args.dataset,
        experiment_prefix=args.experiment_prefix,
        max_concurrency=args.max_concurrency,
    )


def main() -> None:
    config = parse_args()
    runner = RAGEvaluationRunner(config)
    runner.run()


if __name__ == "__main__":
    main()

