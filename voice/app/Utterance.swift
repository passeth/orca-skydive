import Foundation

/// Turns a stream of changing recognition results into finished sentences.
/// Times are seconds in the audio (start, end) and on the clock (now).
struct Utterance {
    var pause = 1.1     // this much silence ends a sentence
    private var fixed = "", loose = ""
    private var through = 0.0, sentThrough = 0.0, changed = 0.0

    var text: String { (fixed + loose).trimmingCharacters(in: .whitespacesAndNewlines) }

    /// Returns true if the visible text changed.
    mutating func add(_ piece: String, start: Double, end: Double, final: Bool, now: Double) -> Bool {
        // A late, polished version of something already sent must not be sent twice.
        guard end > sentThrough + 0.05, start >= sentThrough - 0.2 else { return false }
        let before = text
        if final { fixed += piece; loose = "" } else { loose = piece }
        through = max(through, end)
        guard text != before else { return false }
        changed = now
        return true
    }

    /// The finished sentence, once nothing has changed for `pause` seconds.
    mutating func take(now: Double) -> (text: String, through: Double)? {
        guard !text.isEmpty, now - changed >= pause else { return nil }
        let done = (text, through)
        (fixed, loose, sentThrough) = ("", "", through)
        return done
    }
}

/// Decides when a microphone that went dead is opened again, and when to give up and say so.
struct Revival {
    enum Step: Equatable { case fine, wait, reopen(Int), giveUp }
    static let (settle, window, most) = (0.5, 30.0, 5)      // let the devices settle first; at most 5 tries in 30 seconds
    private var deadSince: Double?, tries: [Double] = []

    mutating func step(alive: Bool, now: Double) -> Step {
        guard !alive else { deadSince = nil; return .fine }
        guard let since = deadSince else { deadSince = now; return .wait }
        guard now - since >= Self.settle else { return .wait }
        tries = tries.filter { now - $0 < Self.window }
        guard tries.count < Self.most else { return .giveUp }
        tries.append(now)
        deadSince = nil
        return .reopen(tries.count)
    }
}

func selfTest() {
    func check(_ ok: Bool, _ what: String) { if !ok { print("FAILED: \(what)"); exit(1) } }
    var u = Utterance()
    check(u.take(now: 9) == nil, "silence sends nothing")
    check(u.add("파란", start: 0, end: 0.5, final: false, now: 1), "first words")
    check(u.add("파란 연 검색", start: 0, end: 1.2, final: false, now: 1.8), "more words")
    check(u.take(now: 2.5) == nil, "a short pause does not split a sentence")
    let first = u.take(now: 3)
    check(first?.text == "파란 연 검색" && first?.through == 1.2, "the pause ends the sentence")
    check(u.take(now: 9) == nil, "sent once")
    check(!u.add("파란 연 검색.", start: 0, end: 1.2, final: true, now: 3.1), "the late final version is ignored")
    check(u.take(now: 9) == nil, "and not sent again")
    check(u.add("아니 ", start: 4, end: 4.5, final: true, now: 10), "next sentence")
    check(u.add("빨간 배", start: 4.5, end: 5, final: false, now: 10.4), "continues it")
    check(u.take(now: 12)?.text == "아니 빨간 배", "joined")
    var r = Revival()
    check(r.step(alive: true, now: 0) == .fine, "a working microphone is left alone")
    check(r.step(alive: false, now: 1) == .wait && r.step(alive: false, now: 1.4) == .wait, "devices get time to settle")
    check(r.step(alive: true, now: 1.45) == .fine && r.step(alive: false, now: 1.6) == .wait, "a short gap is forgotten")
    check(r.step(alive: false, now: 2.1) == .reopen(1), "a dead microphone is opened again")
    check(r.step(alive: true, now: 2.2) == .fine, "and left alone once it works")
    for n in 2...5 {
        let now = Double(n) * 3
        check(r.step(alive: false, now: now) == .wait && r.step(alive: false, now: now + 0.5) == .reopen(n), "try \(n)")
    }
    check(r.step(alive: false, now: 18) == .wait && r.step(alive: false, now: 18.5) == .giveUp, "it gives up and says so, never stays deaf")
    check(r.step(alive: false, now: 60) == .reopen(1), "later troubles count from the start")
    print("selftest passed")
}
