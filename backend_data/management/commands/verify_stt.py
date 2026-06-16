from __future__ import annotations

from pathlib import Path

from django.core.files import File
from django.core.files.storage import default_storage
from django.core.management.base import BaseCommand, CommandError
from django.utils.text import get_valid_filename

from clinicui.services.stt import get_stt_backend, stt_status_from_result


class Command(BaseCommand):
    help = "Verify the configured STT backend with a real audio file."

    def add_arguments(self, parser) -> None:
        parser.add_argument(
            "audio_path",
            nargs="?",
            help="Local audio file path. The command stores it temporarily via default_storage.",
        )
        parser.add_argument(
            "--storage-path",
            default="",
            help="Use an existing default_storage path instead of a local file.",
        )
        parser.add_argument(
            "--keep",
            action="store_true",
            help="Keep the temporary default_storage copy created from audio_path.",
        )
        parser.add_argument(
            "--expect-real",
            action="store_true",
            help="Fail if the configured backend is mock or any fallback/degraded provider.",
        )
        parser.add_argument(
            "--expect-transcript",
            action="store_true",
            help="Fail if STT returns an empty transcript.",
        )

    def handle(self, *args, **options):
        storage_path = str(options.get("storage_path") or "").strip()
        local_path = str(options.get("audio_path") or "").strip()
        created_temp = False

        if storage_path and local_path:
            raise CommandError("Pass either audio_path or --storage-path, not both.")
        if not storage_path and not local_path:
            raise CommandError("Pass a local audio_path or --storage-path.")

        if not storage_path:
            source = Path(local_path)
            if not source.exists() or not source.is_file():
                raise CommandError(f"Audio file not found: {source}")
            safe_name = get_valid_filename(source.name or "verify.wav")
            storage_path = f"stt_verify/{safe_name}"
            with source.open("rb") as fh:
                storage_path = default_storage.save(storage_path, File(fh))
            created_temp = True

        try:
            result = get_stt_backend().transcribe(storage_path)
        finally:
            if created_temp and not bool(options.get("keep")):
                default_storage.delete(storage_path)

        status = stt_status_from_result(result)
        self.stdout.write(f"stt_status={status}")
        self.stdout.write(f"provider={result.provider}")
        self.stdout.write(f"model_id={result.model_id}")
        self.stdout.write(f"language={result.language}")
        self.stdout.write(f"duration_s={result.duration_s}")
        self.stdout.write(f"latency_ms={result.latency_ms}")
        self.stdout.write(f"transcript_chars={len(result.text or '')}")
        if result.text:
            self.stdout.write("transcript:")
            self.stdout.write(result.text)

        if bool(options.get("expect_real")) and status == "degraded":
            raise CommandError(
                "STT is degraded/mock/fallback, not real production STT. "
                f"provider={result.provider!r}"
            )
        if bool(options.get("expect_transcript")) and not result.text:
            raise CommandError("STT returned an empty transcript.")
