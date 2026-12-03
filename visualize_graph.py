from pathlib import Path

from research_assistant.workflow import build_graph

ASSETS = Path(__file__).resolve().parent / "assets"


def unused_service(*args):
    raise RuntimeError("Drawing the graph does not call any service")


def save_graph_image(folder: Path = ASSETS) -> Path:
    drawing = build_graph(unused_service, unused_service).get_graph()
    folder.mkdir(parents=True, exist_ok=True)
    try:
        image = drawing.draw_mermaid_png()
    except Exception as error:
        target = folder / "research_graph.mmd"
        target.write_text(drawing.draw_mermaid(), encoding="utf-8")
        print(f"PNG rendering failed: {error}")
        print(f"Saved the Mermaid source to {target}")
        return target
    target = folder / "research_graph.png"
    target.write_bytes(image)
    print(f"Saved the graph image to {target}")
    return target


if __name__ == "__main__":
    save_graph_image()
