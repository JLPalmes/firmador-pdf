import CryptoKit
import Foundation
import Security

func run() -> Int32 {
    let args = CommandLine.arguments
    let query: [String: Any] = [
        kSecClass as String: kSecClassIdentity,
        kSecReturnRef as String: true,
        kSecMatchLimit as String: kSecMatchLimitAll
    ]
    var result: CFTypeRef?
    let status = SecItemCopyMatching(query as CFDictionary, &result)
    if status == errSecItemNotFound && args.count == 2 && args[1] == "list" { return 0 }
    guard status == errSecSuccess, let identities = result as? [SecIdentity] else { return 1 }
    for identity in identities {
        var certificate: SecCertificate?
        guard SecIdentityCopyCertificate(identity, &certificate) == errSecSuccess,
              let certificate = certificate else { continue }
        let der = SecCertificateCopyData(certificate) as Data
        let identifier = SHA256.hash(data: der).map { String(format: "%02x", $0) }.joined()
        if args.count == 2 && args[1] == "list" {
            print("\(identifier) \(der.base64EncodedString())")
        } else if args.count == 3 && args[1] == "sign" && args[2] == identifier {
            var key: SecKey?
            guard SecIdentityCopyPrivateKey(identity, &key) == errSecSuccess, let key = key else { return 1 }
            let algorithm = SecKeyAlgorithm.rsaSignatureMessagePKCS1v15SHA256
            guard SecKeyIsAlgorithmSupported(key, .sign, algorithm) else { return 1 }
            let message = FileHandle.standardInput.readDataToEndOfFile()
            var error: Unmanaged<CFError>?
            guard let signature = SecKeyCreateSignature(key, algorithm, message as CFData, &error) else { return 1 }
            print((signature as Data).base64EncodedString())
            return 0
        }
    }
    return args.count == 2 && args[1] == "list" ? 0 : 1
}
exit(run())
