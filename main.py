"""Application entrypoint and backward-compatible exports."""

from __future__ import annotations

from app import (
    AppConfig,
    AudioDownloader,
    AudioProcessor,
    LlmIntegration,
    RequestProcessor,
    TextEmbeddings,
    UserInterface,
    VectorDB,
    instrument_class_methods,
    log_call,
    setup_logging,
)


for _cls in (
    VectorDB,
    AudioDownloader,
    AudioProcessor,
    TextEmbeddings,
    LlmIntegration,
    RequestProcessor,
    UserInterface,
):
    instrument_class_methods(_cls)


@log_call
def main() -> None:
    setup_logging()
    config = AppConfig()
    downloader = AudioDownloader(config=config)
    audio_processor = AudioProcessor(config=config)
    embeddings = TextEmbeddings(config=config)
    vector_db = VectorDB(config=config)
    llm = LlmIntegration(config=config)
    processor = RequestProcessor(
        config=config,
        downloader=downloader,
        audio_processor=audio_processor,
        embeddings=embeddings,
        vector_db=vector_db,
        llm=llm,
    )
    ui = UserInterface(processor=processor)
    ui.launch()


if __name__ == "__main__":
    main()
