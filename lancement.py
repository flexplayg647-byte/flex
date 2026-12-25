"""Petit fichier de lancement : le workflow le publie comme main.py, et le vrai jeu devient jeu.py.
Le jeu est charge morceau par morceau pour que le navigateur ne reste pas fige."""
# les memes imports que le jeu, pour que pygbag prepare les bons modules
import asyncio
import ast
import hashlib
import hmac
import json
import math
import os
import random
import re
import sys
import time
import traceback
import webbrowser
import platform
import pygame


def afficher(lignes):
    ecran = pygame.display.get_surface()
    police = pygame.font.SysFont(None, 48)
    ecran.fill((4, 4, 12))
    for i, texte in enumerate(lignes):
        image = police.render(texte[:70], True, (0, 235, 255))
        ecran.blit(image, ((ecran.get_width() - image.get_width()) // 2, 200 + i * 55))
    pygame.display.flip()


async def lancer():
    pygame.init()
    pygame.display.set_mode((1280, 720))
    afficher(["FLEX CYBERPUNK", "Chargement..."])
    await asyncio.sleep(0.1)
    chemin = os.path.join(os.path.dirname(os.path.abspath(__file__)), "jeu.py")
    try:
        with open(chemin, encoding="utf-8") as f:
            arbre = ast.parse(f.read())
        jeu = {"__name__": "__main__", "__file__": chemin}
        for noeud in arbre.body:
            # on s'arrete avant asyncio.run(main()) : main() est lance ici, plus bas
            if isinstance(noeud, ast.Expr) and ast.unparse(noeud).startswith("asyncio.run("):
                break
            if not isinstance(noeud, (ast.FunctionDef, ast.AsyncFunctionDef)):
                await asyncio.sleep(0)      # laisse respirer le navigateur
            exec(compile(ast.Module(body=[noeud], type_ignores=[]), chemin, "exec"), jeu)
        await jeu["main"]()
    except Exception as e:
        traceback.print_exc()
        while True:
            pygame.event.pump()
            afficher(["ERREUR AU DEMARRAGE", repr(e), "Envoie une capture de cet ecran"])
            await asyncio.sleep(0.5)


asyncio.run(lancer())
