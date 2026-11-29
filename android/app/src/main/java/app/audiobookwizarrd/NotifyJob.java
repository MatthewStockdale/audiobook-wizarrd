package app.audiobookwizarrd;

import android.app.job.JobParameters;
import android.app.job.JobService;

/** Holt im Hintergrund neue Meldungen ab (geplant von Notifier). */
public class NotifyJob extends JobService {
    @Override public boolean onStartJob(JobParameters params) {
        new Thread(() -> {
            Notifier.poll(this);
            jobFinished(params, false);
        }).start();
        return true;
    }

    @Override public boolean onStopJob(JobParameters params) {
        return true;
    }
}
