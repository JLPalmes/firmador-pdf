using System;
using System.IO;
using System.Security.Cryptography;
using System.Security.Cryptography.X509Certificates;

static class WindowsIdentity
{
    static int Main(string[] args)
    {
        try
        {
            using (var store = new X509Store(StoreName.My, StoreLocation.CurrentUser))
            {
                store.Open(OpenFlags.ReadOnly | OpenFlags.OpenExistingOnly);
                foreach (var cert in store.Certificates)
                using (cert)
                {
                    if (!cert.HasPrivateKey || cert.PublicKey.Oid.Value != "1.2.840.113549.1.1.1")
                        continue;
                    if (args.Length == 1 && args[0] == "list")
                        Console.WriteLine(cert.Thumbprint + " " + Convert.ToBase64String(cert.RawData));
                    else if (args.Length == 2 && args[0] == "sign" && args[1] == cert.Thumbprint)
                    {
                        using (var key = cert.GetRSAPrivateKey())
                        using (var message = new MemoryStream())
                        {
                            Console.OpenStandardInput().CopyTo(message);
                            var signature = key.SignData(message.ToArray(), HashAlgorithmName.SHA256, RSASignaturePadding.Pkcs1);
                            Console.WriteLine(Convert.ToBase64String(signature));
                        }
                        return 0;
                    }
                }
            }
            return args.Length == 1 && args[0] == "list" ? 0 : 1;
        }
        catch (Exception error)
        {
            Console.Error.WriteLine(error.Message);
            return 1;
        }
    }
}
