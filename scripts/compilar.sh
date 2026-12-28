#!/usr/bin/env bash
# Compila todos os PDFs do projeto (livro, guia, cartoes e mini-livros).
# Uso: ./scripts/compilar.sh   (a partir da raiz do repositorio)
set -euo pipefail
cd "$(dirname "$0")/.."
RAIZ="$(pwd)"
latex() { pdflatex -interaction=nonstopmode -halt-on-error "$@" > /dev/null; }

# 3 passadas: so na terceira o Sumario sai com as paginas certas
latex main.tex && latex main.tex && latex main.tex
latex -jobname=Vanguarda_44_Guia_Rapido -output-directory=guia-rapido guia-rapido/main.tex
latex -jobname=Vanguarda_44_Guia_Rapido -output-directory=guia-rapido guia-rapido/main.tex
latex -jobname=Vanguarda_44_Cartoes_Referencia -output-directory=cartoes cartoes/main.tex

for d in expansoes/*/; do
  (cd "$d" && latex main.tex && latex main.tex)
  (cd "$d/cartoes" && TEXINPUTS=".:$RAIZ:" latex main.tex)
done

for f in main.pdf guia-rapido/Vanguarda_44_Guia_Rapido.pdf cartoes/Vanguarda_44_Cartoes_Referencia.pdf expansoes/*/main.pdf expansoes/*/cartoes/main.pdf; do
  echo "$f: $(pdfinfo "$f" | awk '/^Pages/ {print $2}') paginas"
done
