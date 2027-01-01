package eatland.probe;

import android.app.Activity;
import android.app.Instrumentation;
import android.os.Bundle;
import java.io.File;
import java.io.FileInputStream;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.UUID;

// Separate instrumentation APK, installed only on a fresh synthetic emulator.
// No application classes, debug flag, database key or SQLCipher access required.
public final class UpgradeProbe extends Instrumentation {
    @Override public void onCreate(Bundle args) {
        super.onCreate(args);
        start();
    }

    private static String hex(byte[] data) {
        StringBuilder text = new StringBuilder();
        for (byte value : data) text.append(String.format("%02x", value & 255));
        return text.toString();
    }

    @Override public void onStart() {
        Bundle report = new Bundle();
        try {
            File root = new File(getTargetContext().getNoBackupFilesDir(), "guest");
            File[] guests = root.listFiles();
            if (guests == null || guests.length != 1) throw new IllegalStateException();
            File guest = guests[0];
            String id = UUID.fromString(guest.getName()).toString();
            MessageDigest hash = MessageDigest.getInstance("SHA-256");
            report.putString("scope", hex(hash.digest(id.getBytes(StandardCharsets.US_ASCII))));
            if (!new File(guest, "wrapped.v1").isFile()) throw new IllegalStateException();
            byte[] buffer = new byte[16384];
            for (String name : new String[]{"local.db", "local.db-wal"}) {
                File file = new File(guest, name);
                if (name.equals("local.db") && file.length() == 0) throw new IllegalStateException();
                hash.update(Long.toString(file.length()).getBytes(StandardCharsets.US_ASCII));
                if (file.length() > 0) {
                    try (FileInputStream stream = new FileInputStream(file)) {
                        int n;
                        while ((n = stream.read(buffer)) != -1) hash.update(buffer, 0, n);
                    }
                }
            }
            report.putString("snapshot", hex(hash.digest()));
            finish(Activity.RESULT_OK, report);
        } catch (Exception failure) {
            finish(Activity.RESULT_CANCELED, new Bundle());
        }
    }
}
