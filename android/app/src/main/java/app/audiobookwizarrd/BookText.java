package app.audiobookwizarrd;

import org.json.JSONArray;
import org.json.JSONObject;

import java.text.Normalizer;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;

/** Der Text des E-Books als Wortfolge: je Wort Abschnitt, Zeichenbereich und eine vereinfachte Form zum Vergleichen. */
final class BookText {
    final String lang;
    final long version;
    final String[] titles, texts;
    final String[] norm;
    final int[] section, start, end;
    /** Erstes Wort jedes Abschnitts; sectionFirst[sections] = Anzahl Wörter. */
    final int[] sectionFirst;
    private long[] grams;  // (Hash der drei Wörter ab i) << 32 | i, sortiert

    BookText(JSONObject json) throws Exception {
        lang = json.optString("lang", "en");
        version = json.optLong("version", 0);
        JSONArray s = json.getJSONArray("sections");
        titles = new String[s.length()];
        texts = new String[s.length()];
        sectionFirst = new int[s.length() + 1];
        List<String> n = new ArrayList<>();
        IntList sec = new IntList(), st = new IntList(), en = new IntList();
        for (int i = 0; i < s.length(); i++) {
            JSONObject part = s.getJSONObject(i);
            titles[i] = part.optString("title", "");
            texts[i] = part.optString("text", "");
            sectionFirst[i] = n.size();
            String t = texts[i];
            int k = 0;
            while (k < t.length()) {
                while (k < t.length() && !wordChar(t.charAt(k))) k++;
                int from = k;
                while (k < t.length() && wordChar(t.charAt(k))) k++;
                if (k > from) {
                    String w = normalize(t.substring(from, k));
                    if (!w.isEmpty()) { n.add(w); sec.add(i); st.add(from); en.add(k); }
                }
            }
        }
        sectionFirst[s.length()] = n.size();
        norm = n.toArray(new String[0]);
        section = sec.toArray();
        start = st.toArray();
        end = en.toArray();
    }

    int size() { return norm.length; }

    static boolean wordChar(char c) {
        return Character.isLetterOrDigit(c) || c == '\'' || c == '’';
    }

    /** Kleinbuchstaben ohne Akzente und Satzzeichen, ß als ss: «Über» und «uber», «don't» und «dont» gelten gleich. */
    static String normalize(String w) {
        String d = Normalizer.normalize(w.toLowerCase(java.util.Locale.ROOT), Normalizer.Form.NFD);
        StringBuilder b = new StringBuilder(d.length());
        for (int i = 0; i < d.length(); i++) {
            char c = d.charAt(i);
            if (c == 'ß') b.append("ss");
            else if (Character.isLetterOrDigit(c)) b.append(c);
        }
        return b.toString();
    }

    /** Gehörte Wörter in dieselbe Form; ein erkanntes Wort mit Bindestrich wird zu mehreren. */
    static List<String> split(String heard) {
        List<String> out = new ArrayList<>();
        int k = 0;
        while (k < heard.length()) {
            while (k < heard.length() && !wordChar(heard.charAt(k))) k++;
            int from = k;
            while (k < heard.length() && wordChar(heard.charAt(k))) k++;
            if (k > from) {
                String w = normalize(heard.substring(from, k));
                if (!w.isEmpty()) out.add(w);
            }
        }
        return out;
    }

    static int gram(String a, String b, String c) {
        int h = a.hashCode() * 0x9E3779B1 + b.hashCode();
        return h * 0x85EBCA6B + c.hashCode();
    }

    /** Fundstellen der drei Wörter (höchstens limit, sonst zu häufig, um etwas zu sagen). */
    int[] find(int hash, int limit) {
        if (grams == null) {
            long[] g = new long[Math.max(0, norm.length - 2)];
            for (int i = 0; i < g.length; i++) g[i] = ((long) gram(norm[i], norm[i + 1], norm[i + 2]) << 32) | i;
            Arrays.sort(g);
            grams = g;
        }
        long key = (long) hash << 32;
        int lo = Arrays.binarySearch(grams, key);
        if (lo < 0) lo = -lo - 1;
        int hi = lo;
        while (hi < grams.length && (int) (grams[hi] >> 32) == hash) hi++;
        if (hi - lo > limit) return new int[0];
        int[] out = new int[hi - lo];
        for (int i = lo; i < hi; i++) out[i - lo] = (int) grams[i];
        return out;
    }

    static final class IntList {
        int[] a = new int[1024];
        int n;
        void add(int v) { if (n == a.length) a = Arrays.copyOf(a, n * 2); a[n++] = v; }
        int[] toArray() { return Arrays.copyOf(a, n); }
    }
}
