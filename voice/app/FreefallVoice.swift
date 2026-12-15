import AVFoundation
import SwiftUI

struct Chat: Identifiable, Hashable { let id, title: String }

/// Which chat stays selected when a list arrives. A chat that was renamed, used or closed since it was chosen has to be
/// chosen again; nothing else is picked in its place. Home is the choice only when a bot was just picked.
func selection(_ chats: [Chat], home: String?, keep: Chat?, wanted: String, title: String?) -> String {
    if let keep { return chats.contains(keep) ? keep.id : "" }
    if !wanted.isEmpty { return chats.first { $0.id == wanted && (title == nil || $0.title == title) }?.id ?? "" }
    return home ?? ""
}
struct Line: Identifiable { let id = UUID(); let who, text: String }

/// Shows what the engine says and passes on what you say or press.
@MainActor final class Model: NSObject, ObservableObject, AVSpeechSynthesizerDelegate {
    @Published var on = false
    @Published var state = "off"
    @Published var why = ""
    @Published var ends = 0.0
    @Published var bots: [String] = []
    @Published var chats: [Chat] = []
    @Published var bot = ""
    @Published var chat = ""
    @Published var minutes = 10.0
    @Published var everyApp = false
    private var (anyByDefault, toolsByDefault) = (false, false)      // written by the user in config.json
    @Published var apps = ""
    @Published var screenshots = false
    @Published var coding = false
    @Published var tools = ""          // what the bot has besides app control, as the engine sees it
    @Published var speak = false
    @Published var useMic = true
    @Published var language = "ko-KR"
    @Published var needsDownload = false
    @Published var downloading = false
    @Published var hearing = ""
    @Published var doing = ""
    @Published var lines: [Line] = []
    @Published var micOn = false { didSet { if micOn != oldValue { tellMic() } } }
    @Published var reading = false { didSet { ears.paused = reading; if reading != oldValue { tellMic() } } }     // the microphone rests meanwhile
    @Published var asking = ""          // an app action waiting for your yes or no
    @Published var fromOrca = false     // the panel in Orca filled in the form
    @Published var typed = ""
    private let ears = Ears(), voice = AVSpeechSynthesizer()
    private var engine: Process?, toEngine: FileHandle?, wantedChat = "", wantedTitle: String?, wantedBot = "", keep: Chat?

    override init() {
        super.init()
        voice.delegate = self
        if let file = Bundle.main.url(forResource: "config", withExtension: "json"), let data = try? Data(contentsOf: file),
           let config = try? JSONSerialization.jsonObject(with: data) as? [String: Any] {
            wantedBot = config["bot"] as? String ?? ""
            anyByDefault = config["apps"] as? String == "any"
            toolsByDefault = config["other_tools"] as? Bool == true
            (everyApp, coding) = (anyByDefault, toolsByDefault)
            apps = (config["apps"] as? [String] ?? []).joined(separator: ", ")
            language = config["language"] as? String ?? language
        }
        ears.onPartial = { [weak self] in self?.hearing = $0; self?.send(["do": "partial", "text": $0]) }
        ears.onSentence = { [weak self] in self?.hearing = ""; self?.send(["do": "heard", "text": $0]) }
        ears.onFailure = { [weak self] in self?.micOn = false; self?.add("Problem", $0) }
    }

    // MARK: engine
    func connect() {
        guard engine == nil, let script = Bundle.main.url(forResource: "orca_voice", withExtension: "py") else { return }
        let p = Process(), input = Pipe(), output = Pipe()
        p.executableURL = URL(fileURLWithPath: "/usr/bin/python3")
        p.arguments = ["-I", "-B", script.path, "engine"]
        p.standardInput = input
        p.standardOutput = output
        p.terminationHandler = { [weak self] _ in Task { @MainActor in self?.lostEngine() } }
        do { try p.run() } catch { return add("Problem", "Could not start the engine: \(error.localizedDescription)") }
        (engine, toEngine) = (p, input.fileHandleForWriting)
        Task { [weak self] in
            do {
                for try await line in output.fileHandleForReading.bytes.lines {
                    if let e = try? JSONSerialization.jsonObject(with: Data(line.utf8)) as? [String: Any] { self?.take(e) }
                }
            } catch {}
        }
        send(["do": "bots"])
    }

    private func lostEngine() {
        (engine, toEngine) = (nil, nil)
        if on { add("Problem", "The engine stopped, so the session is over.") }
        (on, state) = (false, "off")
        quiet()
    }

    private func send(_ message: [String: Any]) {
        guard let toEngine, var data = try? JSONSerialization.data(withJSONObject: message) else { return }
        data.append(10)
        try? toEngine.write(contentsOf: data)
    }

    private func tellMic() { send(["do": "mic", "on": micOn && !reading]) }

    private func add(_ who: String, _ text: String) { lines = (lines + [Line(who: who, text: text)]).suffix(60) }

    private func take(_ e: [String: Any]) {
        let text = e["text"] as? String ?? ""
        switch e["event"] as? String {
        case "status":
            let was = on
            (on, state, why) = (e["on"] as? Bool ?? false, e["state"] as? String ?? "off", e["why"] as? String ?? "")
            ends = (e["ends"] as? Double ?? 0) / 1000
            if state != "working" { doing = "" }
            tools = e["tools"] as? String ?? ""
            if was, !on { (coding, everyApp, screenshots) = (toolsByDefault, anyByDefault, false) }
            if on, !was { keep = nil; if useMic { openMic() } }
            if !on { asking = ""; quiet(); if was, !why.isEmpty { add("Session", why) } }
        case "bots":
            bots = e["bots"] as? [String] ?? []
            if bot.isEmpty, bots.contains(wantedBot) { bot = wantedBot }
        case "chats":
            guard e["bot"] as? String == bot else { return }
            let rows = e["chats"] as? [[String: Any]] ?? []
            chats = rows.compactMap { r in (r["id"] as? String).map { Chat(id: $0, title: r["title"] as? String ?? "") } }
            chat = selection(chats, home: rows.first { $0["home"] as? Bool == true }?["id"] as? String, keep: keep, wanted: wantedChat, title: wantedTitle)
            (wantedChat, wantedTitle, keep) = ("", nil, nil)
        case "heard": add(["sent": "You", "answer": "You", "interrupt": "You (stop)", "echo": "Ignored echo"][e["kind"] as? String ?? ""] ?? "You", text)
        case "progress": doing = text
        case "ask": asking = text; NSSound.beep(); show()
        case "asked": asking = ""
        case "mute": mute()
        case "ask_start": if !on { fill(e) }
        case "reply": add(bot, text)
        case "problem": add("Problem", text)
        case "say":
            let u = AVSpeechUtterance(string: text)
            u.voice = AVSpeechSynthesisVoice(language: language)
            reading = true
            voice.speak(u)
            Task {
                repeat { try? await Task.sleep(for: .milliseconds(400)) } while voice.isSpeaking      // also lets the room's echo fade
                reading = false
            }
        case "hush": voice.stopSpeaking(at: .immediate)
        default: break
        }
    }

    nonisolated func speechSynthesizer(_ s: AVSpeechSynthesizer, didFinish u: AVSpeechUtterance) {
        Task { @MainActor in self.send(["do": "spoke"]) }
    }

    /// The panel in Orca can fill in the form, but only a press on Start here starts anything:
    /// any program on this Mac could ask in the panel's name.
    private func fill(_ e: [String: Any]) {
        (wantedChat, wantedTitle, keep) = (e["chat"] as? String ?? "", e["title"] as? String, nil)
        let named = e["bot"] as? String ?? ""
        if named == bot { pickBot() } else { bot = named }
        if let m = e["minutes"] as? Double { minutes = min(120, max(5, m)) }
        everyApp = !(e["apps"] is [String])
        if let list = e["apps"] as? [String] { apps = list.joined(separator: ", ") }
        (coding, screenshots) = (toolsByDefault, false)      // the panel cannot ask for these
        fromOrca = true
        show()
    }

    private func show() {
        NSApp.activate()
        NSApp.windows.first { $0.identifier?.rawValue.contains("main") == true }?.makeKeyAndOrderFront(nil)
    }

    // MARK: buttons
    func answer(_ yes: Bool) { asking = ""; send(["do": "answer", "yes": yes]) }
    func pickBot() { (chats, chat) = ([], ""); if !bot.isEmpty { send(["do": "chats", "bot": bot]) } }

    /// Chats are opened and renamed in Orca, so the list is loaded again whenever this window comes forward.
    func reload() {
        guard !on, !bot.isEmpty, !chats.isEmpty, wantedChat.isEmpty else { return }
        keep = chats.first { $0.id == chat } ?? Chat(id: "", title: "")
        send(["do": "chats", "bot": bot])
    }

    func start() {
        fromOrca = false
        keep = chats.first { $0.id == chat }
        let list = apps.split(whereSeparator: { ", \n".contains($0) }).map(String.init)
        send(["do": "start", "bot": bot, "chat": chat, "title": keep?.title ?? "", "minutes": Int(minutes), "apps": everyApp ? NSNull() : list as Any,
              "screenshots": screenshots, "speak": speak, "coding": coding])
    }

    func openMic() {
        Task {
            do {
                try await ears.start(language: language)
                if !on { ears.stop() }
                micOn = ears.isOn
            } catch {
                micOn = false
                needsDownload = (try? await Ears.needsDownload(language)) ?? false
                add("Problem", error.localizedDescription + " You can type below instead.")
            }
        }
    }

    func mute() { ears.stop(); (micOn, hearing) = (false, "") }
    private func quiet() { mute(); doing = ""; voice.stopSpeaking(at: .immediate) }
    func interrupt() { voice.stopSpeaking(at: .immediate); send(["do": "interrupt"]) }
    func end() { quiet(); send(["do": "end"]) }
    func sendTyped() { send(["do": "heard", "text": typed]); typed = "" }

    func download() {
        downloading = true
        Task {
            do { try await Ears.download(language); needsDownload = false } catch { add("Problem", error.localizedDescription) }
            downloading = false
        }
    }

    var label: String { on && micOn && reading ? "Reading aloud, microphone paused" : Self.label(state, mic: micOn) }
    /// The engine's "listening" only means on with nothing running; whether anything is heard is `mic`.
    nonisolated static func label(_ state: String, mic: Bool) -> String {
        switch state {
        case "listening": mic ? "Listening" : "On, microphone off"
        case "working": "Working"
        case "asking": "Needs your OK"
        case "stopping": "Stopping…"
        case "interrupted": mic ? "Stopped. Say what to do next." : "Stopped. Type what to do next."
        default: "Off"
        }
    }
    nonisolated static func note(_ tools: String) -> String? {
        switch tools {
        case "all": "The bot has its shell and other tools in this session."
        case "unproven": "Guard not seen yet: the bot may still have its other tools."
        case "hands": "Apps only: the guard is refusing the bot's other tools."
        default: nil
        }
    }
    var icon: String { !on ? "mic.slash" : micOn && !reading ? "mic.fill" : "mic.slash.fill" }
}

struct Setup: View {
    @ObservedObject var m: Model
    var body: some View {
        Form {
            if m.fromOrca { Text("Filled in from the Orca Skydive panel in Orca. Check it, then press Start.").foregroundStyle(.orange) }
            Picker("Bot", selection: $m.bot) { Text("Choose").tag(""); ForEach(m.bots, id: \.self) { Text($0).tag($0) } }
                .onChange(of: m.bot) { m.pickBot() }
            Picker("Chat", selection: $m.chat) { Text("Choose").tag(""); ForEach(m.chats) { Text($0.title).tag($0.id) } }.disabled(m.chats.isEmpty)
            Picker("Language", selection: $m.language) { Text("한국어").tag("ko-KR"); Text("English").tag("en-US") }
            Toggle("Use the microphone", isOn: $m.useMic)
            Toggle("Read replies aloud (the microphone pauses meanwhile)", isOn: $m.speak)
            Toggle("Let the bot use any app except blocked ones", isOn: $m.everyApp)
            if !m.everyApp { TextField("Apps it may use", text: $m.apps, prompt: Text("com.apple.Notes")) }
            Toggle("Let the bot see app screenshots", isOn: $m.screenshots)
            Toggle("Leave the bot its shell and other tools (needed for coding)", isOn: $m.coding)
            Text(m.coding ? "The bot keeps every tool it has, including its shell if it has one. It can then go around the app list."
                 : "Needs the guard in the bot's folder. Without it the session ends after your first message.").font(.caption).foregroundStyle(.secondary)
            Slider(value: $m.minutes, in: 5...120, step: 5) { Text("\(Int(m.minutes)) min") }
            if m.needsDownload {
                Button(m.downloading ? "Downloading…" : "Download Apple's speech model") { m.download() }.disabled(m.downloading)
            }
            Button("Start") { m.start() }.buttonStyle(.borderedProminent)
                .disabled(m.bot.isEmpty || m.chat.isEmpty || (!m.everyApp && m.apps.trimmingCharacters(in: .whitespaces).isEmpty))
        }
    }
}

struct Session: View {
    @ObservedObject var m: Model
    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            Text("\(m.bot) · ends \(Date(timeIntervalSince1970: m.ends), style: .relative)").font(.caption).foregroundStyle(.secondary)
            if let note = Model.note(m.tools) { Text(note).font(.caption).foregroundStyle(m.tools == "hands" ? Color.secondary : .orange) }
            if !m.asking.isEmpty {
                VStack(alignment: .leading) {
                    Text(m.asking).fixedSize(horizontal: false, vertical: true)
                    HStack { Button("Allow once") { m.answer(true) }; Button("Don’t allow") { m.answer(false) } }
                    if m.micOn { Text("Or say “허용” or “거절”.").font(.caption).foregroundStyle(.secondary) }
                }.padding(8).background(.orange.opacity(0.2), in: .rect(cornerRadius: 8))
            }
            if !m.hearing.isEmpty { Text(m.hearing).italic() }
            if !m.doing.isEmpty { Label(m.doing, systemImage: "gearshape").lineLimit(3).font(.callout) }
            HStack {
                Button("Stop the bot", systemImage: "stop.fill") { m.interrupt() }.tint(.red).buttonStyle(.borderedProminent)
                Button(m.micOn ? "Mute" : "Unmute", systemImage: m.micOn ? "mic.slash" : "mic") { m.micOn ? m.mute() : m.openMic() }
                Button("End session") { m.end() }
            }
            HStack {
                TextField("Type a correction", text: $m.typed).onSubmit { m.sendTyped() }
                Button("Send") { m.sendTyped() }.disabled(m.typed.isEmpty)
            }
        }
    }
}

struct Panel: View {
    @ObservedObject var m: Model
    var body: some View {
        VStack(alignment: .leading, spacing: 12) {
            Label(m.label, systemImage: m.icon).font(.headline).foregroundStyle(m.micOn ? .red : .primary)
            if m.on { Session(m: m) } else { Setup(m: m) }
            Divider()
            ScrollView {
                VStack(alignment: .leading, spacing: 6) {
                    ForEach(m.lines.reversed()) { l in
                        VStack(alignment: .leading) { Text(l.who).font(.caption).foregroundStyle(.secondary); Text(l.text).textSelection(.enabled) }
                    }
                }.frame(maxWidth: .infinity, alignment: .leading)
            }
        }
        .padding().frame(minWidth: 380, minHeight: 480).onAppear { m.connect() }
            .onReceive(NotificationCenter.default.publisher(for: NSWindow.didBecomeKeyNotification)) { _ in m.reload() }
    }
}

struct FreefallVoice: App {
    @StateObject private var m = Model()
    var body: some Scene {
        Window("Orca Skydive Voice", id: "main") { Panel(m: m) }.windowLevel(.floating).defaultSize(width: 400, height: 620)
        // Stays visible while the window is closed.
        MenuBarExtra {
            Text(m.label)
            if m.on { Button("Stop the bot") { m.interrupt() }; Button("End session") { m.end() } }
            Button("Quit") { NSApp.terminate(nil) }
        } label: { Image(systemName: m.icon) }
    }
}

@main enum Main {
    static func main() {
        if CommandLine.arguments.contains("--selftest") {
            for state in ["off", "listening", "working", "asking", "stopping", "interrupted"] {
                let quiet = Model.label(state, mic: false)
                precondition(!quiet.contains("Listening") && !quiet.contains("Say "), quiet)
            }
            precondition(Model.label("listening", mic: true) == "Listening")
            precondition(Model.note("unproven")!.contains("may still") && Model.note("") == nil)
            let a = Chat(id: "a", title: "Untitled, empty (a)"), b = Chat(id: "b", title: "Home (b)")
            precondition(selection([a, b], home: "b", keep: nil, wanted: "", title: nil) == "b")
            precondition(selection([a, b], home: "b", keep: a, wanted: "", title: nil) == "a")
            precondition(selection([Chat(id: "a", title: "Renamed (a)"), b], home: "b", keep: a, wanted: "", title: nil) == "", "a renamed chat is chosen again")
            precondition(selection([b], home: "b", keep: a, wanted: "", title: nil) == "", "a closed chat is never replaced by Home")
            precondition(selection([a, b], home: "b", keep: nil, wanted: "a", title: a.title) == "a")
            precondition(selection([a, b], home: "b", keep: nil, wanted: "a", title: "Old name (a)") == "")
            precondition(selection([b], home: "b", keep: nil, wanted: "a", title: nil) == "")
            return selfTest()
        }
        FreefallVoice.main()
    }
}
