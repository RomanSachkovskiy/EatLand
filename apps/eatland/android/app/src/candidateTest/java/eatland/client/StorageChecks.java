package eatland.client;

import android.app.Activity;
import android.app.Instrumentation;
import android.database.Cursor;
import android.os.Bundle;

import net.zetetic.database.sqlcipher.SQLiteDatabase;
import net.zetetic.database.sqlcipher.SQLiteException;

import java.io.File;
import java.io.FileInputStream;
import java.nio.charset.StandardCharsets;
import java.security.SecureRandom;
import java.util.Arrays;
import java.util.UUID;

// Run only on a disposable device. No account, production files or test framework required.
public final class StorageChecks extends Instrumentation {
    @Override public void onCreate(Bundle args) {
        super.onCreate(args);
        start();
    }

    @Override public void onStart() {
        Bundle report = new Bundle();
        try {
            System.loadLibrary("sqlcipher");
            verify();
            report.putString("result", "PASS");
            finish(Activity.RESULT_OK, report);
        } catch (Exception | AssertionError | LinkageError failure) {
            report.putString("result", "FAIL");
            report.putString("error", failure.getClass().getName());
            for (StackTraceElement frame : failure.getStackTrace()) {
                if (frame.getClassName().startsWith("eatland.client.")) {
                    report.putString("location", frame.toString());
                    if (!frame.getMethodName().equals("require")) break;
                }
            }
            finish(Activity.RESULT_CANCELED, report);
        }
    }

    private static void require(boolean condition) {
        if (!condition) throw new AssertionError();
    }

    private void verify() throws Exception {
        File root = getTargetContext().getNoBackupFilesDir();
        String id = UUID.randomUUID().toString();
        File dir = new File(root, "check-" + id);
        require(dir.mkdir());
        GuestKey keys = new GuestKey(dir);
        File file = new File(dir, "check.db");
        String marker = "synthetic-" + UUID.randomUUID();
        byte[] secret = keys.load(true);
        try {
            try (SQLiteDatabase db = CipherStore.connect(file, secret, true)) {
                db.execSQL("PRAGMA temp_store=MEMORY");
                require(db.enableWriteAheadLogging());
                db.execSQL("CREATE TABLE guest(id TEXT PRIMARY KEY NOT NULL, payload TEXT)");
                db.execSQL("INSERT INTO guest VALUES (?,?)", new Object[]{id, marker});
                db.setVersion(1);
                db.beginTransaction();
                try {
                    CipherStore.migrate(db, id, false);
                    db.execSQL("UPDATE guest SET payload=NULL");
                    // Deliberately roll back both the migration and the profile update.
                } finally {
                    db.endTransaction();
                }
                require(db.getVersion() == 1);
                db.beginTransaction();
                try {
                    CipherStore.migrate(db, id, false);
                    db.setTransactionSuccessful();
                } finally {
                    db.endTransaction();
                }
                require(db.getVersion() == 2);
                db.execSQL("CREATE TEMP TABLE pending AS SELECT payload FROM guest");
                scan(dir, marker);
            }
            Arrays.fill(secret, (byte) 0);
            new SecureRandom().nextBytes(secret);
            boolean rejected = false;
            try (SQLiteDatabase db = CipherStore.connect(file, secret, false);
                 Cursor rows = db.rawQuery("SELECT count(*) FROM guest", (String[]) null)) {
                rows.moveToFirst();
            } catch (SQLiteException expected) {
                rejected = true;
            }
            require(rejected && file.isFile());
            Arrays.fill(secret, (byte) 0);
            secret = keys.load(false);
            try (SQLiteDatabase db = CipherStore.connect(file, secret, false);
                 Cursor rows = db.rawQuery("SELECT payload,revision FROM guest", (String[]) null);
                 Cursor version = db.rawQuery("PRAGMA cipher_version", (String[]) null);
                 Cursor integrity = db.rawQuery("PRAGMA cipher_integrity_check", (String[]) null)) {
                require(rows.moveToFirst() && marker.equals(rows.getString(0)) && rows.getInt(1) == 0);
                require(version.moveToFirst() && version.getString(0).startsWith("4.22."));
                require(!integrity.moveToFirst());
                db.setVersion(3);
                try {
                    CipherStore.migrate(db, id, false);
                    throw new AssertionError();
                } catch (MainActivity.Failure expected) {
                    require("schema".equals(expected.code) && db.getVersion() == 3);
                }
            }
            scan(dir, marker);
            keys.delete();
            try {
                keys.load(false);
                throw new AssertionError();
            } catch (MainActivity.Failure expected) {
                require("key".equals(expected.code) && file.isFile());
            }
        } finally {
            Arrays.fill(secret, (byte) 0);
            keys.delete();
            for (File child : dir.listFiles()) require(child.delete());
            require(dir.delete());
        }
    }

    private static void scan(File dir, String marker) throws Exception {
        for (File child : dir.listFiles()) {
            require(child.isFile() && child.length() < 4_000_000);
            byte[] data = new byte[(int) child.length()];
            try (java.io.DataInputStream input = new java.io.DataInputStream(new FileInputStream(child))) {
                input.readFully(data);
            }
            require(!new String(data, StandardCharsets.ISO_8859_1).contains(marker));
            require(!new String(data, StandardCharsets.UTF_16LE).contains(marker));
        }
    }
}
