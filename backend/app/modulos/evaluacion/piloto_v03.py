"""Prepara el piloto por contexto controlado, sin invocar modelos ni registrar calificaciones."""

import argparse
import hashlib
import json
from pathlib import Path
from random import Random

from pypdf import PdfReader

from app.modulos.contenidos.schemas import RESOURCE_SCHEMAS, ContentRequest
from app.modulos.contenidos.servicios.prepare_direct_content_service import (
    PrepareDirectContentService,
)
from app.modulos.documentos.servicios.mediawiki_service import MediaWikiService
from app.modulos.evaluacion.offline_review import DIMENSIONS
from app.modulos.proveedores_ia.schemas import GenerationRequest
from app.modulos.rag.prompts.educational_prompt import INSTRUCTIONS, canonical_json


def fingerprint(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def sources(case, materials):
    path = materials / case["pdf"]
    reader = PdfReader(path)
    pdf_hash = hashlib.sha256(path.read_bytes()).hexdigest()
    teacher = []
    for page in case["pages"]:
        text = " ".join(reader.pages[page - 1].extract_text().split())
        if not text:
            raise ValueError(f"Página vacía: {path.name}, {page}")
        teacher.append(
            dict(
                citation_id=f"S{len(teacher) + 1}",
                title=path.name,
                page=page,
                document_sha256=pdf_hash,
                text=text,
            )
        )
    wiki, _ = MediaWikiService().preview(*case["wiki"])
    # Primer párrafo de contenido; el artículo de muestreo comienza con un pie de ilustración.
    excerpt = next(p for p in wiki.text.split("\n\n") if len(p) >= 100)
    external = dict(
        citation_id=f"S{len(teacher) + 1}",
        title=wiki.source.title,
        text=excerpt,
        url=wiki.source.url,
        attribution=wiki.source.attribution,
        license=wiki.source.license_name,
        license_url=wiki.source.license_url,
    )
    return teacher, external


def prepare(cases, materials):
    prompts, runs = {}, []
    if len(cases) != 2 or len({case["course"] for case in cases}) != 2:
        raise ValueError("Se requieren dos asignaturas distintas.")
    for case in cases:
        teacher, external = sources(case, materials)
        if set(case["objectives"]) != set(RESOURCE_SCHEMAS):
            raise ValueError("Cada asignatura debe cubrir los seis recursos.")
        for kind, objective in case["objectives"].items():
            request = ContentRequest(
                course=case["course"],
                topic=case["topic"],
                resource_type=kind,
                difficulty="intermediate",
                learning_objective=case["case"] + " " + objective,
                student_answer=case["student_answer"] if kind == "FEEDBACK" else None,
            )
            direct = PrepareDirectContentService().prepare(request)
            arms = {"direct": direct.generation_request}
            for scope, context in (
                ("teacher", teacher),
                ("teacher_wikipedia", [*teacher, external]),
            ):
                arms[scope] = GenerationRequest(
                    instructions=INSTRUCTIONS,
                    prompt=canonical_json(
                        {
                            "request": request.model_dump(mode="json", exclude_none=True),
                            "output_schema": RESOURCE_SCHEMAS[kind].model_json_schema(),
                            "sources": context,
                        }
                    ),
                )
            for scope, message in arms.items():
                key = f"{case['id']}-{kind}-{scope}"
                if key in prompts:
                    raise ValueError(f"Caso duplicado: {key}")
                if len(message.instructions + message.prompt) > 12000:
                    raise ValueError(f"Contexto demasiado largo: {key}")
                prompts[key] = message.model_dump()
                for provider in ("gemini", "openai", "claude"):
                    runs.append(
                        dict(
                            case=key,
                            provider=provider,
                            prompt_sha256=fingerprint(canonical_json(prompts[key])),
                        )
                    )
    Random(20261202).shuffle(runs)
    for index, run in enumerate(runs, 1):
        run["review_id"] = f"P{index:03d}"
    return prompts, runs


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cases", type=Path, required=True)
    parser.add_argument("--materials", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument(
        "--prompts", type=Path, help="Copia local de mensajes con extractos docentes"
    )
    args = parser.parse_args()
    cases = json.loads(args.cases.read_text(encoding="utf-8-sig"))
    prompts, runs = prepare(cases, args.materials)
    manifest = dict(
        protocol="piloto-contexto-fijo-v1",
        status="prepared",
        repetitions=1,
        case_sha256=fingerprint(canonical_json(cases)),
        review_dimensions=DIMENSIONS,
        runs=runs,
    )
    args.output.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    if args.prompts:
        args.prompts.write_text(
            json.dumps(prompts, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
    print(f"{len(prompts)} mensajes preparados; {len(runs)} ejecuciones planificadas.")


if __name__ == "__main__":
    main()
