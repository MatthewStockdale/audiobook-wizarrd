package app.audiobookwizarrd;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.HashMap;
import java.util.List;
import java.util.Map;

/** Gehörtes im Buchtext finden und Wort für Wort zuordnen.
 *  1. Finden: Dreiergruppen gehörter Wörter im Buch nachschlagen; die Stelle, auf die die meisten zeigen, gewinnt.
 *  2. Zuordnen: längste gemeinsame Wortfolge zwischen Gehörtem und dieser Stelle (kleine Hörfehler zählen als gleich).
 *  Jedes zugeordnete Buchwort erhält die Zeit seines gehörten Worts; Wörter dazwischen werden verteilt.
 *  Was sich nicht zuordnen lässt (Ansagen, Musik, Text, der im E-Book fehlt), bekommt keine Zeit. */
final class Aligner {
    static final int MAX_HITS = 40;  // häufigere Dreiergruppen sagen nichts über die Stelle
    static final int MAX_GAP = 30;   // längere Lücken im Buch sind wohl nicht vorgelesen worden

    /** Ein Buchwort mit Zeit in ms im ganzen Hörbuch. */
    static final class Anchor {
        final long time;
        final int word;
        Anchor(long time, int word) { this.time = time; this.word = word; }
    }

    private Aligner() {}

    /** Buchwort, das dem ersten gehörten Wort entspricht, oder -1. Nur Fundstellen in [lo, hi). */
    static int locate(BookText book, List<String> heard, int lo, int hi) {
        int grams = heard.size() - 2;
        if (grams < 3) return -1;
        Map<Integer, Integer> votes = new HashMap<>();
        Map<Integer, List<Integer>> offsets = new HashMap<>();
        for (int i = 0; i < grams; i++) {
            for (int p : book.find(BookText.gram(heard.get(i), heard.get(i + 1), heard.get(i + 2)), MAX_HITS)) {
                if (p < lo || p >= hi) continue;
                if (!heard.get(i).equals(book.norm[p]) || !heard.get(i + 1).equals(book.norm[p + 1])) continue;
                int offset = p - i;
                int bucket = Math.floorDiv(offset, 16);
                votes.merge(bucket, 1, Integer::sum);
                offsets.computeIfAbsent(bucket, k -> new ArrayList<>()).add(offset);
            }
        }
        int best = 0, bestBucket = 0;
        for (Map.Entry<Integer, Integer> e : votes.entrySet()) {
            int b = e.getKey();
            int sum = e.getValue() + votes.getOrDefault(b - 1, 0) + votes.getOrDefault(b + 1, 0);
            if (sum > best) { best = sum; bestBucket = b; }
        }
        if (best < Math.max(3, grams / 10)) return -1;
        List<Integer> all = new ArrayList<>();
        for (int b = bestBucket - 1; b <= bestBucket + 1; b++) if (offsets.containsKey(b)) all.addAll(offsets.get(b));
        Integer[] sorted = all.toArray(new Integer[0]);
        Arrays.sort(sorted);
        return sorted[sorted.length / 2];
    }

    static boolean same(String a, String b) {
        if (a.equals(b)) return true;
        int la = a.length(), lb = b.length();
        if (Math.min(la, lb) < 4 || Math.abs(la - lb) > 1) return false;
        return distanceAtMostOne(a, b);
    }

    private static boolean distanceAtMostOne(String a, String b) {
        if (a.length() > b.length()) { String t = a; a = b; b = t; }
        boolean replace = a.length() == b.length();
        int i = 0, j = 0;
        boolean edited = false;
        while (i < a.length() && j < b.length()) {
            if (a.charAt(i) == b.charAt(j)) { i++; j++; continue; }
            if (edited) return false;
            edited = true;
            if (replace) i++;  // ein Buchstabe anders
            j++;               // sonst ein Buchstabe zu viel im längeren Wort
        }
        return true;  // was übrig bleibt, ist höchstens ein Buchstabe am Ende des längeren Worts
    }

    /** Paare (gehört i, Buch j), streng steigend, aus der längsten gemeinsamen Folge in book[from, to). */
    static int[][] align(List<String> heard, BookText book, int from, int to) {
        int n = heard.size(), m = Math.max(0, to - from);
        int[][] dp = new int[n + 1][m + 1];
        for (int i = n - 1; i >= 0; i--) {
            String h = heard.get(i);
            for (int j = m - 1; j >= 0; j--) {
                dp[i][j] = same(h, book.norm[from + j]) ? dp[i + 1][j + 1] + 1 : Math.max(dp[i + 1][j], dp[i][j + 1]);
            }
        }
        List<int[]> pairs = new ArrayList<>();
        int i = 0, j = 0;
        while (i < n && j < m) {
            if (same(heard.get(i), book.norm[from + j]) && dp[i][j] == dp[i + 1][j + 1] + 1) { pairs.add(new int[]{i, from + j}); i++; j++; }
            else if (dp[i + 1][j] >= dp[i][j + 1]) i++;
            else j++;
        }
        return pairs.toArray(new int[0][]);
    }

    /** Gehörte Wörter (Form wie BookText.split, mit Startzeit) an der Stelle um expected (oder überall) zuordnen.
     *  Leere Liste: nicht gefunden. */
    static List<Anchor> match(BookText book, List<String> heard, long[] times, int expected) {
        int pos = -1;
        if (expected >= 0) pos = locate(book, heard, Math.max(0, expected - 400), Math.min(book.size(), expected + 4000));
        if (pos < 0) pos = locate(book, heard, 0, book.size());
        List<Anchor> out = new ArrayList<>();
        if (pos < 0) return out;
        int from = Math.max(0, pos - 30), to = Math.min(book.size(), pos + heard.size() + heard.size() / 3 + 40);
        int[][] pairs = align(heard, book, from, to);
        if (pairs.length < Math.max(4, heard.size() * 3 / 10)) return out;
        // Einzelne Treffer am Rand, weit weg vom nächsten, sind meist zufällig gleiche Wörter («und», «the»)
        int a = 0, b = pairs.length - 1;
        while (a < b && pairs[a + 1][1] - pairs[a][1] > 8) a++;
        while (b > a && pairs[b][1] - pairs[b - 1][1] > 8) b--;
        for (int k = a; k <= b; k++) {
            int word = pairs[k][1];
            long time = times[pairs[k][0]];
            out.add(new Anchor(time, word));
            if (k < b) {
                int next = pairs[k + 1][1];
                long nextTime = times[pairs[k + 1][0]];
                int gap = next - word;
                if (gap > 1 && gap <= MAX_GAP && nextTime > time) {
                    for (int g = 1; g < gap; g++) out.add(new Anchor(time + (nextTime - time) * g / gap, word + g));
                }
            }
        }
        return out;
    }
}
