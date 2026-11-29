package app.audiobookwizarrd;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertNull;
import static org.junit.Assert.assertTrue;

import org.json.JSONArray;
import org.json.JSONObject;
import org.junit.Test;

import java.io.File;
import java.nio.file.Files;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;
import java.util.Random;

public class ReadAlongTest {
    private static BookText book(String... sections) throws Exception {
        JSONArray s = new JSONArray();
        for (String t : sections) s.put(new JSONObject().put("title", "T").put("text", t));
        return new BookText(new JSONObject().put("lang", "en").put("version", 7).put("sections", s));
    }

    private static final String[] VOCAB = ("the and of to a in he was that it his with for as had on at by but not they be from "
        + "logen ninefingers sword cold hill river north snow ran fell blood fire stone road night dark wind grey bethod "
        + "shanka ferro glokta bayaz jezal west city tower gate horse spear shield axe king prince blade crow mountain").split(" ");

    /** Ein langes Buch aus Zufallswörtern: häufige kleine Wörter wie im echten Text. */
    private static String randomText(int words, long seed) {
        Random r = new Random(seed);
        StringBuilder b = new StringBuilder();
        for (int i = 0; i < words; i++) {
            if (i > 0) b.append(i % 17 == 0 ? ".\n" : " ");
            b.append(VOCAB[r.nextInt(r.nextBoolean() ? 20 : VOCAB.length)]);
        }
        return b.toString();
    }

    @Test public void woerterVereinfacht() {
        assertEquals("uber", BookText.normalize("Über"));
        assertEquals("dont", BookText.normalize("don’t"));
        assertEquals("strasse", BookText.normalize("Straße,"));
        assertEquals(Arrays.asList("half", "sleeve"), BookText.split(" half-sleeve."));
        assertTrue(Aligner.same("colour", "color"));
        assertTrue(Aligner.same("grey", "gray"));
        assertFalse(Aligner.same("the", "she"));
        assertFalse(Aligner.same("stone", "stoned2"));
    }

    @Test public void zeichenbereicheJeAbschnitt() throws Exception {
        BookText t = book("Chapter One\nThe sky was grey.", "Logen ran.");
        assertEquals(8, t.size());
        assertEquals(1, t.section[6]);
        assertEquals("Logen", t.texts[1].substring(t.start[6], t.end[6]));
        assertEquals(6, t.sectionFirst[1]);
    }

    @Test public void stelleImLangenBuchMitHoerfehlern() throws Exception {
        BookText t = book(randomText(30_000, 1), randomText(30_000, 2));
        int at = 41_234;
        List<String> heard = new ArrayList<>();
        List<Long> times = new ArrayList<>();
        for (int i = 0; i < 80; i++) {
            if (i == 10) continue;                                        // ein Wort überhört
            heard.add(i == 20 ? t.norm[at + i] + "s" : t.norm[at + i]);   // ein Wort falsch verstanden
            times.add(1_000_000L + i * 400);
            if (i == 30) { heard.add("um"); times.add(1_000_000L + i * 400 + 200); }  // eins zu viel
        }
        long[] tm = new long[times.size()];
        for (int i = 0; i < tm.length; i++) tm[i] = times.get(i);
        int pos = Aligner.locate(t, heard, 0, t.size());
        assertTrue("gefunden bei " + pos, Math.abs(pos - at) <= 2);
        List<Aligner.Anchor> anchors = Aligner.match(t, heard, tm, -1);
        assertTrue(anchors.size() >= 75);
        for (Aligner.Anchor a : anchors) {
            int i = a.word - at;
            assertTrue("Wort " + a.word, i >= 0 && i < 80);
            if (i != 10 && i != 20) assertEquals(1_000_000L + i * 400, a.time);
        }
        // das überhörte Wort liegt zwischen seinen Nachbarn
        long ten = anchors.stream().filter(a -> a.word == at + 10).findFirst().get().time;
        assertTrue(ten > 1_000_000L + 9 * 400 && ten < 1_000_000L + 11 * 400);
    }

    @Test public void erwarteteStelleZuerst() throws Exception {
        // Derselbe Satz zweimal im Buch: die Stelle nach der letzten bekannten gewinnt
        String repeated = " Logen Ninefingers drew his sword and walked into the cold grey snow of the north again ";
        BookText t = book(randomText(5000, 3) + repeated + randomText(5000, 4) + repeated + randomText(5000, 5));
        List<String> heard = BookText.split(repeated);
        int half = t.size() / 2;
        int first = Aligner.locate(t, heard, 0, half);
        int second = Aligner.locate(t, heard, half, t.size());
        assertTrue(first > 0 && second > first + 4000);
        long[] tm = new long[heard.size()];
        for (int i = 0; i < tm.length; i++) tm[i] = i * 300L;
        assertEquals(second, Aligner.match(t, heard, tm, second - 20).get(0).word);
        assertEquals(first, Aligner.match(t, heard, tm, first + 30).get(0).word);
    }

    @Test public void nichtImBuch() throws Exception {
        BookText t = book(randomText(20_000, 6));
        List<String> heard = BookText.split("Dies ist eine Produktion von Hörbuch Hamburg, gelesen von einem bekannten Sprecher, viel Vergnügen beim Zuhören");
        long[] tm = new long[heard.size()];
        assertTrue(Aligner.match(t, heard, tm, -1).isEmpty());
    }

    @Test public void auf16kHz() {
        AudioWindow.Resampler r = new AudioWindow.Resampler(10);
        for (int i = 0; i < 44_100; i++) r.add((float) Math.sin(i * 2 * Math.PI * 440 / 44_100), 44_100);
        float[] out = r.samples();
        assertTrue(Math.abs(out.length - 16_000) <= 1);
        // 440 Hz bleiben 440 Hz: Wert nach 1/4 Periode ungefähr 1
        assertEquals(1.0, out[(int) Math.round(16_000 / 440.0 / 4)], 0.1);
    }

    @Test public void zuordnungBleibtGespeichert() throws Exception {
        File dir = Files.createTempDirectory("abw-readalong").toFile();
        File f = new File(dir, "timeline.txt");
        ReadAlong.Store s = new ReadAlong.Store(f, 7, 1000);
        assertEquals(60_000, s.nextMissing(61_000, 200_000));
        s.add(60_000, true, Arrays.asList(new Aligner.Anchor(60_500, 100), new Aligner.Anchor(61_000, 101)));
        s.add(90_000, false, new ArrayList<>());
        assertEquals(120_000, s.nextMissing(61_000, 200_000));
        assertEquals(-1, s.nextMissing(61_000, 100_000));
        assertEquals(Boolean.TRUE, s.window(75_000));
        assertEquals(Boolean.FALSE, s.window(95_000));
        assertNull(s.window(125_000));
        assertEquals(120_000, s.coveredUntil(70_000));
        assertEquals(101 + 26, s.expected(71_000));
        assertEquals(60_500, s.timeOf(99, 40));

        ReadAlong.Store again = new ReadAlong.Store(f, 7, 1000);
        assertEquals(Boolean.FALSE, again.window(95_000));
        assertEquals(61_000, again.timeOf(101, 0));
        // anderes EPUB (neue Fassung): Zuordnung beginnt neu
        ReadAlong.Store other = new ReadAlong.Store(f, 8, 1000);
        assertNull(other.window(75_000));
    }

    @Test public void erkannteWoerter() throws Exception {
        List<Whisper.Word> w = Whisper.parse("[[0,300,\" Hello\"],[300,500,\" [Musik]\"],[500,900,\" world.\"]]");
        assertEquals(2, w.size());
        assertEquals("world.", w.get(1).text);
        assertEquals(500, w.get(1).start);
    }
}
