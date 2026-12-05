# Firmador de PDF

**Autor: Juan Luis Palmés Martín.**

Aplicación de escritorio para firmar PDF localmente. Tk proporciona la interfaz
y pyHanko compone la firma PAdES. Los certificados instalados usan un componente
pequeño por plataforma que solicita la operación de firma al sistema. La clave
privada instalada permanece en su almacén. Para PKCS#12, pyHanko descifra la
copia en memoria con la contraseña introducida en la interfaz.

## Instalación

Descarga el instalador desde la [última versión](https://github.com/JLPalmes/firmador-pdf/releases/latest).
En Windows, ejecuta el instalador `.exe`. La aplicación queda
disponible en el menú Inicio y se puede desinstalar desde Aplicaciones instaladas.
En macOS, abrir la imagen DMG y arrastrar Firmador de PDF a Aplicaciones.

El selector de certificados instalados muestra primero los vigentes aptos para
firmar. «Mostrar todos» abre la lista completa de identidades compatibles.
«Recordar como mi certificado» guarda localmente la huella del certificado y lo
muestra por defecto mientras siga cumpliendo el filtro.

## Licencia

Firmador de PDF se distribuye bajo la [GNU Affero General Public License, versión 3](LICENSE).
Las dependencias conservan sus propias licencias. Los avisos se incluyen en los paquetes.

## Construcción

Usar un entorno Python con Tk, las dependencias de `requirements.txt` y
PyInstaller. Ejecutar `windows/build.ps1` en Windows o `macos/build.sh` en macOS.
Los paquetes incluyen sus dependencias de ejecución. Para compilar en Windows
se necesita Inno Setup 6. El equipo de compilación macOS necesita Swift y
determina la arquitectura del DMG.

## Alcance

- El acceso al almacén instalado se limita a certificados RSA del usuario.
- La firma es PAdES básica. No solicita un sello de tiempo ni consulta el estado de revocación.
- El modo instalado incorpora el certificado del firmante. La disponibilidad
  de los emisores en el visor afecta a la validación de la cadena.
- La escritura requiere un sistema de archivos que admita enlaces duros para
  publicar el PDF acabado sin sobrescribir un destino que aparezca durante la firma.
- La construcción de macOS no realiza notarización.
