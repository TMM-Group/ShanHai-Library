"""Install a selected optional PDF engine in its own local environments. Windows x64."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys

WEIGHTS = {
    'dtocr': ('inclusionAI/DT-OCR-1.0', '0ead0a95d2abedcd4de881472d21a8090984bef4'),
    'paddle': ('PaddlePaddle/PaddleOCR-VL-1.8', '7ce6ff8e4aac449e61f6086641912161b09216ae'),
}
BASE = Path(__file__).resolve().parent
HOME = Path(os.environ.get('SHANHAI_MINERU_HOME') or BASE / 'data' / 'engines').absolute()
CLI = 'from mineru.kit.main import main; main()'
FETCH = """import sys
from huggingface_hub import snapshot_download
snapshot_download(repo_id=sys.argv[1], revision=sys.argv[2], local_dir=sys.argv[3],
                  allow_patterns=['*.json', '*.jinja', '*.safetensors', '*.model'], token=False)
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('engine', choices=['mineru', *WEIGHTS])
    flags = parser.add_mutually_exclusive_group()
    flags.add_argument('--plan', action='store_true', help='Show steps without installing or downloading')
    flags.add_argument('--check', action='store_true', help='Verify local components without downloading')
    args = parser.parse_args()
    env = dict(os.environ, MINERU_HOME=str(HOME / 'mineru-models'), HF_HUB_DISABLE_TELEMETRY='1')
    if args.check:
        env.update(HF_HUB_OFFLINE='1', TRANSFORMERS_OFFLINE='1', MINERU_MODEL_SOURCE='local')
    if not args.plan:
        if os.name != 'nt':
            parser.error('This installer targets Windows.')
        if not args.check and not shutil.which('uv'):
            parser.error('Install uv first. See docs/search-preview.md.')
        for path in [HOME, *(HOME/k for k in ('mineru', 'vision', 'mineru-models', args.engine))]:
            if path.resolve() != path or path.is_symlink() or getattr(path, 'is_junction', lambda: False)():
                parser.error('Use a dedicated local folder without links.')

    def run(*cmd):
        if args.plan:
            print(subprocess.list2cmdline([str(c) for c in cmd]))
        else:
            subprocess.run(cmd, env=env, check=True)

    def environment(name, packages):
        target = HOME / name
        exe = target / 'Scripts' / 'python.exe'
        if not args.check:
            if not exe.is_file():
                if target.exists() and any(target.iterdir()):
                    parser.error('Refusing to overwrite an existing directory: ' + str(target))
                run('uv', 'venv', '--python', sys.executable, target)
            run('uv', 'pip', 'install', '--python', exe, *packages)
        return exe

    print('Optional PDF engine:', args.engine, '  Location:', HOME, flush=True)
    if not args.check and not args.plan:
        HOME.mkdir(parents=True, exist_ok=True)
    mineru = environment('mineru', ['mineru==4.5.6'])
    # DT-OCR and PaddleOCR-VL share the local page layout detector.
    kit = [mineru, '-I', '-B', '-X', 'utf8', '-c', CLI, 'models']
    tier = ['--tier', 'basic', '--small-backend', 'onnx']
    if not args.check:
        run(*kit, 'download', *tier, '--source', 'huggingface')
    run(*kit, 'verify', *tier)
    if args.engine in WEIGHTS:
        vision = environment('vision', ['transformers==5.25.0', 'torch==2.10.0', 'torchvision==0.25.0',
                                        'pillow==13.0.0', 'sentencepiece==0.2.3', 'protobuf==7.37.1'])
        folder = HOME / args.engine
        if not args.check:
            run(vision, '-I', '-B', '-c', FETCH, *WEIGHTS[args.engine], folder)
        run(vision, '-I', '-B', '-c',
            'import torch, torchvision, sys; from transformers import AutoProcessor, AutoModelForImageTextToText; '
            'AutoProcessor.from_pretrained(sys.argv[1], local_files_only=True, trust_remote_code=False)', folder)
        if not args.plan and not (folder / 'model.safetensors').is_file():
            parser.error('Model weights missing.')
    if not args.plan:
        print('Local files checked. Run the sample in the PDF recognition dialog.')


if __name__ == '__main__':
    main()
