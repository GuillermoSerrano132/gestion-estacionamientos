# Gestión Eficiente de Estacionamientos

Proyecto universitario colaborativo desarrollado en Python.

## Objetivo

Desarrollar un sistema para gestionar un estacionamiento,
según los requisitos del trabajo universitario.

## Organización del proyecto

- src/: código del programa y conexión con la base de datos.
- docs/: documentación, diagramas y diseño de la base de datos.
- tests/: pruebas del programa.

## Equipo y responsabilidades

- Guillermo Serrano: Arquitectura, base de datos común e integración de las partes.
- Benjamin Zamora: Propietario: liberar/bloquear estacionamiento y una funcionalidad propia.
- Vicente Peña: Cliente: reservar/cancelar o liberar una reserva y una funcionalidad propia.
- Nicolas Portilla: Administrador: asignar/reasignar estacionamientos y una funcionalidad propia.

## Cómo trabajaremos

- Compartiremos el código mediante este repositorio.
- Cada integrante trabajará en su propia rama.
- Revisaremos los cambios antes de incorporarlos a la rama main.
- Compartiremos los scripts que crean la base de datos.
- Cada integrante tendrá su propia base de datos local para pruebas.
- Los archivos de bases de datos locales no se subirán a GitHub.

## Estado actual

Las funcionalidades del propietario están implementadas.

## TODO

- [ ] Guillermo Serrano: integrar el módulo del propietario con la base de datos común y vincular cada propietario 1:1 con su usuario real, reemplazando las identidades de demostración. Esta relación es usuario–propietario; un propietario puede tener varios estacionamientos.

## Cómo ejecutar el proyecto

Requiere Python 3.10 o superior. No necesita compilación.
Desde la carpeta del proyecto:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m streamlit run main.py
```

En Windows, activar el entorno con `.venv\Scripts\activate`.
Abrir `http://localhost:8501` en el navegador.