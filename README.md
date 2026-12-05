# Firmador de PDF

Aplicaci�n de escritorio para firmar PDF localmente. Tk proporciona la interfaz
y pyHanko compone la firma PAdES. Los certificados instalados usan un componente
peque�o por plataforma que solicita la operaci�n de firma al sistema. La clave
privada instalada permanece en su almac�n. Para PKCS#12, pyHanko descifra la
copia en memoria con la contrase�a introducida en la interfaz.

## Construcci�n

Usar un entorno Python con Tk, las dependencias de `requirements.txt` y
PyInstaller. Ejecutar `windows/build.ps1` en Windows o `macos/build.sh` en macOS.
Los paquetes tienen sus propias dependencias de ejecuci�n. El equipo de
compilaci�n macOS necesita Swift y determina la arquitectura del DMG.

## Alcance y verificaci�n pendiente

- El acceso al almac�n instalado se limita a certificados RSA del usuario.
- La firma es PAdES b�sica. No solicita un sello de tiempo ni consulta el estado de revocaci�n.
- El modo instalado incorpora el certificado del firmante. La disponibilidad
  de los emisores en el visor afecta a la validaci�n de la cadena.
- La escritura requiere un sistema de archivos que admita enlaces duros para
  publicar el PDF acabado sin sobrescribir un destino que aparezca durante la firma.
- Falta probar ambos modos de extremo a extremo y construir los paquetes. La
  construcci�n de macOS tampoco realiza notarizaci�n.
