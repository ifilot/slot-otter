# Handleidingen bouwen:   make             -> build/handleiding-{classic,forge}.pdf
# Tekeningen opnieuw:     make tekeningen  (Blender, zie README.md)
# DOS-schermen opnieuw:   make schermen    (uit de meldingen van het stuurprogramma)
.PHONY: all pdf tekeningen schermen clean

all: pdf

pdf:
	latexmk

tekeningen:
	python3 render/render.py

schermen:
	python3 render/schermen.py

clean:
	rm -rf build
