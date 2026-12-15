import AVFoundation
import os
import Speech

struct EarsError: LocalizedError { let errorDescription: String?; init(_ s: String) { errorDescription = s } }

/// Shared with the audio system's own thread: when sound last arrived, and whether to ignore it for now.
final class Gate: Sendable {
    private let state = OSAllocatedUnfairLock(initialState: (last: 0.0, closed: false))
    func beat() { state.withLock { $0.last = ProcessInfo.processInfo.systemUptime } }
    var last: Double { state.withLock { $0.last } }
    var closed: Bool { get { state.withLock { $0.closed } } set { state.withLock { $0.closed = newValue } } }
}

/// The microphone and Apple's on-device speech recognition. Nothing opens the
/// microphone except `start`, which only the Start and Unmute buttons call.
/// Sound is never saved and never leaves this Mac.
@MainActor final class Ears {
    var onPartial: (String) -> Void = { _ in }
    var onSentence: (String) -> Void = { _ in }
    var onFailure: (String) -> Void = { _ in }
    var prepare: (AVAudioEngine) throws -> Void = { _ in }      // tests point it at a virtual microphone
    private(set) var isOn = false
    private var engine: AVAudioEngine?, analyzer: SpeechAnalyzer?, input: AsyncStream<AnalyzerInput>.Continuation?, wanted: AVAudioFormat?
    private let gate = Gate()
    /// True while a reply is read aloud, so the bot doesn't hear itself. macOS's echo cancelling isn't used: on some devices it
    /// stopped the microphone or all but silenced it, with nothing to show for it.
    var paused: Bool { get { gate.closed } set { gate.closed = newValue } }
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

    func start(language: String) async throws {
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
        (self.engine, self.analyzer, self.input, self.wanted) = (engine, analyzer, input, wanted)
        do {
            try await analyzer.start(inputSequence: stream)
            guard mine == run else { return }
            try open(engine)
        } catch {
            stop()
            throw error
        }
        isOn = true
        listen(transcriber, analyzer)
    }

    /// Connects the microphone to the recognition that is running, the first time and after macOS stopped it.
    private func open(_ engine: AVAudioEngine) throws {
        guard let wanted, let input else { return }
        try prepare(engine)
        let node = engine.inputNode, device = node.inputFormat(forBus: 0), output = node.outputFormat(forBus: 0)
        let now = output.sampleRate == device.sampleRate ? output : device      // after a change, output can be out of date
        guard now.channelCount > 0, now.sampleRate > 0 else { throw EarsError("No microphone was found.") }
        Self.tap(node, now, wanted, input, gate)
        gate.beat()
        try engine.start()
    }

    /// macOS stops an audio engine when the devices change. Without this the app would say "Listening" and hear nothing.
    private func reopen(_ attempt: Int) {
        engine?.inputNode.removeTap(onBus: 0)
        engine?.stop()
        if attempt > 2 { engine = AVAudioEngine() }        // the same one did not stay on
        if let engine { try? open(engine) }        // if this fails, the next check sees it
    }

    /// Outside the main actor: the audio system calls the block on its own thread.
    nonisolated private static func tap(_ node: AVAudioInputNode, _ from: AVAudioFormat, _ to: AVAudioFormat,
                                        _ input: AsyncStream<AnalyzerInput>.Continuation, _ gate: Gate) {
        var converter: AVAudioConverter?
        node.installTap(onBus: 0, bufferSize: 2048, format: from) { buffer, _ in
            gate.beat()
            if gate.closed { return }
            if converter?.inputFormat != buffer.format {
                converter = AVAudioConverter(from: buffer.format, to: to)
                if buffer.format.channelCount > 1 { converter?.channelMap = [0] }
            }
            let room = AVAudioFrameCount(Double(buffer.frameLength) * to.sampleRate / buffer.format.sampleRate) + 64
            guard let converter, let out = AVAudioPCMBuffer(pcmFormat: to, frameCapacity: room) else { return }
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
        var sentence = Utterance(), revival = Revival()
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
                    switch revival.step(alive: self.engine?.isRunning == true && clock() - self.gate.last < 2, now: clock()) {
                    case .fine, .wait: break
                    case .reopen(let attempt): self.reopen(attempt)
                    case .giveUp:
                        self.stop()
                        return self.onFailure("The microphone stopped and could not be opened again. Check it, then press Unmute.")
                    }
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
        (engine, analyzer, input, wanted, tasks) = (nil, nil, nil, nil, [])
    }
}
