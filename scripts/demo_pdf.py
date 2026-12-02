import argparse
from pathlib import Path

import httpx


def main():
    parser = argparse.ArgumentParser(description="Joue deux événements fictifs et exporte le PDF.")
    parser.add_argument("--url", default="http://127.0.0.1:8000")
    parser.add_argument("--output", default="runtime/Rapport_Demo.pdf")
    args = parser.parse_args()
    with httpx.Client(base_url=args.url, timeout=120) as client:
        def post(path, data):
            response = client.post(path, json=data)
            response.raise_for_status()
            return response.json()

        credentials = post("/api/auth/login", {"username": "participant", "password": "Demo-Cyber!2026"})
        client.headers["Authorization"] = "Bearer " + credentials["token"]
        simulation = post("/api/simulations", {"incident": "Ransomware", "sector": "Santé",
                                              "difficulty": "Intermédiaire", "count": 2})
        path = "/api/simulations/" + simulation["id"]
        for index, decision in enumerate([
            "Je vérifie le périmètre, préserve les journaux et alerte la cellule de crise.",
            "Je prépare la reprise de service, vérifie les sauvegardes et notifie les métiers.",
        ]):
            simulation = post(path + "/decision", {"event": index, "text": decision})
        response = client.get(path + "/report.pdf")
        response.raise_for_status()
        output = Path(args.output)
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_bytes(response.content)
        print(f"Score : {simulation['evaluation']['score']} / 100")
        print(output.resolve())


if __name__ == "__main__":
    main()

