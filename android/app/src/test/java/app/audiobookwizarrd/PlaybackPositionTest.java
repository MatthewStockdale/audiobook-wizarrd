package app.audiobookwizarrd;

import org.junit.Test;
import static org.junit.Assert.*;

public class PlaybackPositionTest {
    @Test public void positionAcrossTracksIncludesOffsets() {
        assertEquals(37000L, PlaybackPosition.globalMs(new long[]{0, 30000}, 1, 7000));
    }
    @Test public void restoreUsesCorrectTrackAndLocalPosition() {
        assertEquals(1, PlaybackPosition.trackFor(new long[]{0, 30000, 60000}, 37500));
        assertEquals(7500L, PlaybackPosition.localMs(new long[]{0, 30000, 60000}, 37500));
    }
    @Test public void bookDurationAndSeekingAcrossBoundary() {
        long[] starts = {0, 30000, 60000};
        assertEquals(90000L, PlaybackPosition.totalMs(starts, new long[]{30000, 30000, 30000}, 0));
        assertEquals(2, PlaybackPosition.trackFor(starts, 61000));
        assertEquals(1000L, PlaybackPosition.localMs(starts, 61000));
    }
    @Test public void failedSyncTimeIsIncludedInNextClose() {
        java.util.ArrayList<String> sent = new java.util.ArrayList<>();
        PlaybackPosition.Progress progress = new PlaybackPosition.Progress((id, close, position, listened) -> {
            sent.add(id + ":" + close + ":" + listened);
            if (sent.size() == 1) throw new Exception("network");
        });
        progress.send("a", false, 1000, 2000);
        progress.send("a", true, 2000, 3000);
        assertEquals(java.util.Arrays.asList("a:false:2000", "a:true:5000"), sent);
    }
    @Test public void failedCloseIsRetriedBeforeAnotherSession() {
        java.util.ArrayList<String> sent = new java.util.ArrayList<>();
        PlaybackPosition.Progress progress = new PlaybackPosition.Progress((id, close, position, listened) -> {
            sent.add(id + ":" + close + ":" + listened);
            if (sent.size() == 1) throw new Exception("network");
        });
        progress.send("a", true, 1000, 2000);
        progress.send("b", false, 3000, 4000);
        assertEquals(java.util.Arrays.asList("a:true:2000", "a:true:2000", "b:false:4000"), sent);
    }
    @Test public void missingOffsetUsesPreviousTrackEnd() {
        assertEquals(30000L, PlaybackPosition.startMs(false, 0, 0, 30000));
        assertEquals(42000L, PlaybackPosition.startMs(true, 42000, 0, 30000));
    }
    @Test public void clampNegativeTimes() {
        assertEquals(0L, PlaybackPosition.globalMs(new long[]{0}, 0, -42));
        assertEquals(0, PlaybackPosition.trackFor(new long[]{0}, -1));
    }
}
