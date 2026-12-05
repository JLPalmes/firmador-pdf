# Firmador de PDF

Aplicación de escritorio para firmar PDF localmente. Tk proporciona la interfaz
y pyHanko compone la firma PAdES. Los certificados instalados usan un componente
pequeño por plataforma que solicita la operación de firma al sistema. La clave
privada instalada permanece en su almacén. Para PKCS#12, pyHanko descifra la
copia en memoria con la contraseña introducida en la interfaz.

## Construcción

Usar un entorno Python con Tk, las dependencias de `requirements.txt` y
PyInstaller. Ejecutar `windows/build.ps1` en Windows o `macos/build.sh` en macOS.
Los paquetes tienen sus propias dependencias de ejecución. El equipo de
compilación macOS necesita Swift y determina la arquitectura del DMG.

## Alcance y verificación pendiente

- El acceso al almacén instalado se limita a certificados RSA del usuario.
- La firma es PAdES básica. No solicita un sello de tiempo ni consulta el estado de revocación.
- El modo instalado incorpora el certificado del firmante. La disponibilidad
  de los emisores en el visor afecta a la validación de la cadena.
- La escritura requiere un sistema de archivos que admita enlaces duros para
  publicar el PDF acabado sin sobrescribir un destino que aparezca durante la firma.
- Falta probar ambos modos de extremo a extremo y construir los paquetes. La
  construcción de macOS tampoco realiza notarización.
