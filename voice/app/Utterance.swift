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
    print("selftest passed")
}
