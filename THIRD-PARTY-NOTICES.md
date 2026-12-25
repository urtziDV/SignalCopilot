# Avisos de componentes de terceros

SignalCopilot se distribuye bajo **GNU Affero General Public License v3.0 (AGPL-3.0)**. Este archivo resume las licencias de las dependencias directas de terceros. Las dependencias transitivas se incluyen en las distribuciones instaladas y conservan sus propios avisos de copyright y licencia.

Las versiones indicadas son las utilizadas en el entorno de desarrollo del proyecto; la versión instalada puede variar dentro del rango declarado en `frontend/package.json` y `backend/pyproject.toml`.

## Frontend

| Componente | Licencia | Proyecto |
|---|---|---|
| React | MIT | https://github.com/facebook/react |
| React DOM | MIT | https://github.com/facebook/react |
| Zustand | MIT | https://github.com/pmndrs/zustand |
| lucide-react | ISC | https://github.com/lucide-icons/lucide |
| qrcode.react | ISC | https://github.com/zpao/qrcode.react |
| Tailwind CSS | MIT | https://github.com/tailwindlabs/tailwindcss |
| TypeScript | Apache-2.0 | https://github.com/microsoft/TypeScript |
| Vite | MIT | https://github.com/vitejs/vite |
| @vitejs/plugin-react | MIT | https://github.com/vitejs/vite-plugin-react |

## Backend

| Componente | Licencia | Proyecto |
|---|---|---|
| FastAPI | MIT | https://github.com/fastapi/fastapi |
| Uvicorn | BSD-3-Clause | https://github.com/Kludex/uvicorn |
| SQLAlchemy | MIT | https://www.sqlalchemy.org |
| aiosqlite | MIT | https://github.com/omnilib/aiosqlite |
| Pydantic | MIT | https://github.com/pydantic/pydantic |
| pydantic-settings | MIT | https://github.com/pydantic/pydantic-settings |
| openpyxl | MIT | https://openpyxl.readthedocs.io |
| ReportLab | BSD-3-Clause | https://www.reportlab.com |
| python-multipart | Apache-2.0 | https://github.com/Kludex/python-multipart |
| Pillow | MIT-CMU | https://python-pillow.org |
| pypdf | BSD-3-Clause | https://github.com/py-pdf/pypdf |
| httpx | BSD-3-Clause | https://github.com/encode/httpx |
| pysnmp | BSD-2-Clause | https://github.com/lextudio/pysnmp |
| asyncua | LGPL-3.0-or-later | https://github.com/FreeOpcUa/opcua-asyncio |
| pytest | MIT | https://github.com/pytest-dev/pytest |
| pytest-asyncio | Apache-2.0 | https://github.com/pytest-dev/pytest-asyncio |

## Notas

- **asyncua** se distribuye bajo LGPL-3.0-or-later. Se usa como dependencia opcional para el navegador OPC UA. El código fuente de asyncua está disponible en su repositorio oficial.
- Los componentes de terceros se utilizan sin modificación. Sus textos de licencia completos están disponibles en los paquetes instalados y en los repositorios enlazados.
- Para solicitar el código fuente de SignalCopilot bajo AGPL-3.0: https://github.com/urtziDV/SignalCopilot
