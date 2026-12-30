"""Offline workers for the optional CPU models. Only page pixels cross the pipe."""
import base64
import contextlib
import io
import json
import os
from pathlib import Path
import re
import sys
import tempfile


def layout_worker(home):
    from PIL import Image
    from mineru.model.layout.pp_doclayout_v4_onnx import PPDocLayoutV4LayoutModelONNX
    weights = home / "mineru-models/models/MinerU-4.5_models_onnx/Layout/PP-DocLayoutV4/inference.onnx"
    model = PPDocLayoutV4LayoutModelONNX(str(weights), device="cpu", intra_op_num_threads=4)

    def layout(png, _):
        with Image.open(io.BytesIO(png)) as image:
            boxes = model.predict(image.convert("RGB"))
        return [[b["label"], list(map(int, b["bbox"]))] for b in boxes
                if b["label"] not in ("image", "header_image", "footer_image", "number", "reference",
                                      "formula_number", "seal", "inline_formula")]
    return layout


def vision_worker(home, backend):
    from PIL import Image
    import torch
    from transformers import AutoModelForImageTextToText, AutoProcessor
    torch.set_num_threads(min(6, os.cpu_count() or 2))
    folder = home / backend
    processor = AutoProcessor.from_pretrained(folder, local_files_only=True, trust_remote_code=False)
    model = AutoModelForImageTextToText.from_pretrained(
        folder, dtype=torch.float32, local_files_only=True, trust_remote_code=False).eval()
    dt = backend == "dtocr"
    prompts = (dict(text="Extract the text in the image.", table="Parse the table in the image into OTSL.",
                    formula="Identify the formula in the image and represent it using LATEX format.")
               if dt else dict(text="OCR:", table="Table Recognition:", formula="Formula Recognition:"))

    @torch.inference_mode()
    def recognize(image, kind):
        image.thumbnail((1344, 1344))
        content = [{"type": "text", "text": prompts[kind]}, {"type": "image", "image": image}]
        messages = [{"role": "user", "content": content if dt else content[::-1]}]
        if dt:
            prompt = processor.apply_chat_template(messages, tokenize=False, add_generation_prompt=True,
                                                   enable_thinking=False)
            inputs = processor(text=[prompt], images=[image], return_tensors="pt")
        else:
            inputs = processor.apply_chat_template(
                messages, tokenize=True, add_generation_prompt=True, return_dict=True, return_tensors="pt",
                processor_kwargs={"images_kwargs":{"size":{"shortest_edge":processor.image_processor.size["shortest_edge"],
                                                           "longest_edge": 1024 * 1024}}})
        cap = 2048 if kind == "table" else 1024
        ids = model.generate(**inputs, do_sample=False, max_new_tokens=cap)
        generated = ids[:, inputs["input_ids"].shape[1]:]
        if generated.shape[1] == cap:
            raise ValueError("Truncated generation")
        text = processor.batch_decode(generated, skip_special_tokens=kind != "table")[0].strip()
        if kind == "formula":
            return "$$" + text.strip("$") + "$$"
        if kind == "table":
            # Both models may use OTSL. Keep cell boundaries for search without executing markup.
            text = re.sub(r"<(?:[fulx]cel|ecel|nl|row|cell|end_of_sentence|/s|[|]im_end[|])>", " ", text)
            return "<table>" + text + "</table>"
        return text

    def page(png, boxes):
        image = Image.open(io.BytesIO(png)).convert("RGB")
        parts, references = [], []
        if not boxes:
            boxes = [("text", (0, 0, *image.size))]
        for label, bounds in boxes:
            x1, y1, x2, y2 = bounds
            if x2 <= x1 or y2 <= y1:
                continue
            block = image.crop((max(x1-2,0), max(y1-2,0), min(x2+2,image.width), min(y2+2,image.height)))
            kind = {"display_formula":"formula", "table":"table"}.get(label, "text")
            (references if label == "reference_content" else parts).append(recognize(block, kind))
        if references:
            parts.extend(["References", *references])
        return "\n".join(parts)
    return page


def run():
    wire = sys.stdout.buffer
    backend = sys.argv[1]
    home = Path(os.environ["MINERU_HOME"]).parent
    with contextlib.redirect_stdout(sys.stderr), contextlib.ExitStack() as stack:
        if backend == "layout":
            parse = layout_worker(home)
        elif backend in ("paddle", "dtocr"):
            parse = vision_worker(home, backend)
        elif backend == "mineru":
            from mineru.parser import MinerUParser
            parser = stack.enter_context(MinerUParser(tier="basic", parse_mode="ocr"))
            def parse(png, _):
                with tempfile.TemporaryDirectory(prefix="shanhai-page-") as name:
                    path = Path(name) / "page.png"
                    path.write_bytes(png)
                    return parser.parse(path).markdown()
        else:
            raise ValueError("Unknown model")
        for line in sys.stdin.buffer:
            try:
                data, layout = line.split(b" ", 1)
                reply = {"value": parse(base64.b64decode(data, validate=True), json.loads(layout))}
            except Exception as exc:
                reply = {"error": type(exc).__name__}
            wire.write(b"SHANHAI " + json.dumps(reply, ensure_ascii=False).encode("utf-8") + b"\n")
            wire.flush()


if __name__ == "__main__":
    run()
