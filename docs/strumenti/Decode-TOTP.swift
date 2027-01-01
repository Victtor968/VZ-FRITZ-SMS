import Foundation
import AppKit
import Vision
import CoreImage

struct DecodeError: Error {}
func key(from handler: VNImageRequestHandler) throws -> String {
    let request = VNDetectBarcodesRequest()
    request.symbologies = [.qr]
    try handler.perform([request])
    let results = request.results ?? []
    guard results.count == 1, let value = results[0].payloadStringValue,
          let c = URLComponents(string: value), c.scheme?.lowercased() == "otpauth", c.host?.lowercased() == "totp" else { throw DecodeError() }
    let keys = (c.queryItems ?? []).filter { $0.name.lowercased() == "secret" }
    guard keys.count == 1, let k = keys[0].value else { throw DecodeError() }
    let clean = k.replacingOccurrences(of: " ", with: "").uppercased()
    guard clean.range(of: "^[A-Z2-7]{16,128}$", options: .regularExpression) != nil else { throw DecodeError() }
    return clean
}
if CommandLine.arguments.contains("--selftest") {
    let fake = "JBSWY3DPEHPK3PXP"
    let filter = CIFilter(name: "CIQRCodeGenerator")!
    filter.setValue(Data("otpauth://totp/LAB?secret=\(fake)&issuer=LAB".utf8), forKey: "inputMessage")
    guard let output = filter.outputImage?.transformed(by: CGAffineTransform(scaleX: 8, y: 8)), let cg = CIContext().createCGImage(output, from: output.extent), try key(from: VNImageRequestHandler(cgImage: cg)) == fake else { exit(1) }
    print("Self-test locale: OK (QR fittizio, appunti non modificati)")
    exit(0)
}
let pb = NSPasteboard.general
// Prefer clipboard images: no screenshot is written to disk by this utility.
guard let image = (pb.readObjects(forClasses: [NSImage.self], options: nil) as? [NSImage])?.first, let data = image.tiffRepresentation else {
    print("Nessun QR negli appunti. Premi Control-Shift-Command-4 e seleziona solo il QR.")
    exit(2)
}
do {
    let secret = try key(from: VNImageRequestHandler(data: data))
    pb.clearContents()
    guard pb.setString(secret, forType: .string) else { exit(3) }
    print("Chiave copiata negli appunti. Incollala direttamente nel campo Segreto TOTP su Home Assistant. Non inviarla in chat. Dopo averla incollata, copia un testo qualsiasi per sostituirla.")
} catch {
    print("QR non riconosciuto o non TOTP. Ritaglia unicamente il QR completo e riprova.")
    exit(2)
}
