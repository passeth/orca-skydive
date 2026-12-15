import AVFoundation
import Speech

struct EarsError: LocalizedError { let errorDescription: String?; init(_ s: String) { errorDescription = s } }

/// The microphone and Apple's on-device speech recognition. Nothing opens the
/// microphone except `start`, which only the Start and Unmute buttons call.
/// Sound is never saved and never leaves this Mac.
@MainActor final class Ears {
    var onPartial: (String) -> Void = { _ in }
    var onSentence: (String) -> Void = { _ in }
    var onFailure: (String) -> Void = { _ in }
    private(set) var isOn = false
    private var engine: AVAudioEngine?, analyzer: SpeechAnalyzer?, input: AsyncStream<AnalyzerInput>.Continuation?
    private var tasks: [Task<Void, Never>] = []
    private var run = 0

    static func transcriber(_ language: String) async throws -> SpeechTranscriber {
        guard let locale = await SpeechTranscriber.supportedLocale(equivalentTo: Locale(identifier: language)) else {
            throw EarsError("This Mac can't recognize \(language) on the device.")
        }
        return SpeechTranscriber(locale: locale, preset: .progressiveTranscription)
    }

    /// Whether the model is missing from this Mac. `AssetInventory.status` can't tell: until an app
    /// reserves a language it says "supported" even for a model that is already installed.
    static func needsDownload(_ language: String) async throws -> Bool {
        _ = try await transcriber(language)
        let wanted = Locale(identifier: language).identifier(.bcp47)
        return await !SpeechTranscriber.installedLocales.contains { $0.identifier(.bcp47) == wanted }
    }

    /// Only called from the Download button.
    static func download(_ language: String) async throws {
        try await AssetInventory.assetInstallationRequest(supporting: [try await transcriber(language)])?.downloadAndInstall()
    }

    func start(language: String, cancelEcho: Bool) async throws {
        guard !isOn else { return }
        run += 1
        let mine = run
        if try await Self.needsDownload(language) { throw EarsError("The speech model for this language isn't on this Mac yet. Use Download.") }
        guard await AVCaptureDevice.requestAccess(for: .audio) else {
            throw EarsError("Microphone access is off for Orca Skydive Voice in System Settings.")
        }
        let transcriber = try await Self.transcriber(language)
        if await AssetInventory.status(forModules: [transcriber]) != .installed, let locale = transcriber.selectedLocales.first {
            try await AssetInventory.reserve(locale: locale)
        }
        let analyzer = SpeechAnalyzer(modules: [transcriber])
        guard let wanted = await SpeechAnalyzer.bestAvailableAudioFormat(compatibleWith: [transcriber]) else {
            throw EarsError("No usable audio format for speech recognition.")
        }
        guard mine == run else { return }   // stopped while we were getting ready
        let (stream, input) = AsyncStream<AnalyzerInput>.makeStream()
        let engine = AVAudioEngine()
        if cancelEcho { try engine.inputNode.setVoiceProcessingEnabled(true) }
        let natural = engine.inputNode.outputFormat(forBus: 0)
        guard natural.channelCount > 0, let converter = AVAudioConverter(from: natural, to: wanted) else { throw EarsError("No microphone was found.") }
        if natural.channelCount > 1 { converter.channelMap = [0] }
        Self.tap(engine.inputNode, natural, wanted, converter, input)
        (self.engine, self.analyzer, self.input) = (engine, analyzer, input)
        do {
            try await analyzer.start(inputSequence: stream)
            guard mine == run else { return }
            try engine.start()
        } catch {
            stop()
            throw error
        }
        isOn = true
        listen(transcriber, analyzer)
    }

    /// Outside the main actor: the audio system calls the block on its own thread.
    nonisolated private static func tap(_ node: AVAudioInputNode, _ from: AVAudioFormat, _ to: AVAudioFormat, _ converter: AVAudioConverter,
                                        _ input: AsyncStream<AnalyzerInput>.Continuation) {
        node.installTap(onBus: 0, bufferSize: 2048, format: from) { buffer, _ in
            let room = AVAudioFrameCount(Double(buffer.frameLength) * to.sampleRate / from.sampleRate) + 64
            guard let out = AVAudioPCMBuffer(pcmFormat: to, frameCapacity: room) else { return }
            var fed = false
            converter.convert(to: out, error: nil) { _, status in
                status.pointee = fed ? .noDataNow : .haveData
                defer { fed = true }
                return fed ? nil : buffer
            }
            if out.frameLength > 0 { input.yield(AnalyzerInput(buffer: out)) }
        }
    }

    private func listen(_ transcriber: SpeechTranscriber, _ analyzer: SpeechAnalyzer) {
        let clock = { ProcessInfo.processInfo.systemUptime }
        var sentence = Utterance()
        tasks = [
            Task { [weak self] in
                do {
                    for try await r in transcriber.results {
                        guard let self, self.isOn else { return }
                        if sentence.add(String(r.text.characters), start: r.range.start.seconds, end: r.range.end.seconds, final: r.isFinal, now: clock()) {
                            self.onPartial(sentence.text)
                        }
                    }
                } catch {
                    guard let self, self.isOn else { return }
                    self.stop()
                    self.onFailure("Speech recognition stopped: \(error.localizedDescription)")
                }
            },
            Task { [weak self] in
                while !Task.isCancelled {
                    try? await Task.sleep(for: .milliseconds(100))
                    guard let self, self.isOn else { return }
                    if let done = sentence.take(now: clock()) {
                        self.onSentence(done.text)
                        try? await analyzer.finalize(through: CMTime(seconds: done.through, preferredTimescale: 1000))
                    }
                }
            }
        ]
    }

    func stop() {
        run += 1
        isOn = false
        engine?.inputNode.removeTap(onBus: 0)
        engine?.stop()
        input?.finish()
        tasks.forEach { $0.cancel() }
        if let analyzer { Task { await analyzer.cancelAndFinishNow() } }
        (engine, analyzer, input, tasks) = (nil, nil, nil, [])
    }
}
