package eatland.client;

import android.content.Context;
import android.database.Cursor;

import net.zetetic.database.sqlcipher.SQLiteDatabase;

import java.io.File;
import java.util.Arrays;
import java.util.HashMap;
import java.util.Map;
import java.util.UUID;

import io.flutter.plugin.common.MethodCall;

import eatland.client.MainActivity.Failure;

public final class CipherStore implements MainActivity.Store {
    @Override public Object execute(Context context, MethodCall call) throws Exception {
        File root = new File(context.getNoBackupFilesDir(), "guest");
        if (!root.isDirectory() && !root.mkdir()) throw new Failure("io");
        File[] scopes = root.listFiles();
        if (scopes == null) throw new Failure("io");
        boolean open = call.method.equals("open");
        boolean create = scopes.length == 0;
        String expected = call.argument("guest");
        if (!open && !call.method.equals("save") && !call.method.equals("kitchen")) throw new Failure("unavailable");
        if (create && !open) throw new Failure("conflict");
        if (create && !Boolean.TRUE.equals(call.argument("create"))) return null;
        if (scopes.length > 1) throw new Failure("damaged");
        System.loadLibrary("sqlcipher");
        File scope = create ? new File(root, UUID.randomUUID().toString()) : scopes[0];
        if (create && !scope.mkdir()) throw new Failure("io");
        String id = scope.getName();
        if (!open && !id.equals(expected)) throw new Failure("conflict");
        File file = new File(scope, "local.db");
        if (!create && (!file.isFile() || file.length() == 0)) throw new Failure("damaged");
        byte[] secret;
        try {
            secret = new GuestKey(scope).load(create);
        } catch (Exception failure) {
            throw new Failure("key");
        }
        try (SQLiteDatabase db = connect(file, secret, create)) {
            db.execSQL("PRAGMA temp_store=MEMORY");
            db.execSQL("PRAGMA foreign_keys=ON");
            try (Cursor version = db.rawQuery("PRAGMA cipher_version", (String[]) null)) {
                if (!version.moveToFirst() || version.getString(0).isEmpty()) {
                    throw new Failure("unavailable");
                }
            }
            String request = call.method.equals("kitchen") ? call.argument("request") : null;
            db.beginTransaction();
            try {
                migrate(db, id, create);
                Map<String, Object> row = read(db, id);
                Object result = open ? row : call.method.equals("kitchen")
                        ? Kitchen.begin(db, id, request, 10) : save(db, call, row, id);
                db.setTransactionSuccessful();
                if (result != null || !call.method.equals("kitchen")) return result;
            } finally {
                db.endTransaction();
            }
            // Only a freshly committed intent may reach this transaction.
            return Kitchen.finish(db, id, request, 10);
        } finally {
            Arrays.fill(secret, (byte) 0);
        }
    }

    static SQLiteDatabase connect(File file, byte[] secret, boolean create) {
        // Override the driver's default corruption handler: never delete on open failure.
        return SQLiteDatabase.openDatabase(file.getAbsolutePath(), secret, null,
                create ? SQLiteDatabase.CREATE_IF_NECESSARY : SQLiteDatabase.OPEN_READWRITE,
                (database, exception) -> { throw exception; }, null);
    }

    static void migrate(SQLiteDatabase db, String id, boolean create) throws Failure {
        int version = db.getVersion();
        if (create && version == 0) {
            db.execSQL("CREATE TABLE guest (id TEXT PRIMARY KEY NOT NULL, payload TEXT)");
            db.execSQL("INSERT INTO guest(id) VALUES (?)", new Object[]{id});
            version = 1;
        }
        if (version == 1) {
            db.execSQL("ALTER TABLE guest ADD COLUMN revision INTEGER NOT NULL DEFAULT 0");
            db.setVersion(2);
            version = 2;
        }
        if (version == 2) {
            Kitchen.migrate(db);
            db.setVersion(3);
            version = 3;
        }
        if (version == 3) {
            db.execSQL("ALTER TABLE guest ADD COLUMN epoch INTEGER NOT NULL DEFAULT 0");
            db.execSQL("CREATE TABLE meal(id TEXT PRIMARY KEY NOT NULL, guest TEXT NOT NULL REFERENCES guest(id), rev INTEGER NOT NULL CHECK(rev>0), version TEXT NOT NULL REFERENCES edition(id), data TEXT NOT NULL)");
            db.execSQL("CREATE INDEX meal_page ON meal(guest,id)");
            db.execSQL("CREATE TABLE meal_history(meal TEXT NOT NULL REFERENCES meal(id), rev INTEGER NOT NULL, data TEXT NOT NULL, PRIMARY KEY(meal,rev))");
            db.setVersion(4);
            version = 4;
        }
        if (version == 4) {
            db.execSQL("CREATE TABLE kitchen_intent(seq INTEGER PRIMARY KEY, guest TEXT NOT NULL REFERENCES guest(id), token TEXT NOT NULL, kind TEXT NOT NULL, body TEXT NOT NULL, base INTEGER NOT NULL CHECK(base>=0), state TEXT NOT NULL CHECK(state IN ('pending','applied','aborted')), result TEXT, UNIQUE(guest,token), CHECK((state='applied')=(result IS NOT NULL)))");
            db.execSQL("CREATE INDEX kitchen_latest ON kitchen_intent(guest,seq DESC)");
            db.execSQL("CREATE UNIQUE INDEX kitchen_pending ON kitchen_intent(guest) WHERE state='pending'");
            db.setVersion(5);
        } else if (version != 5) {
            throw new Failure("schema");
        }
    }

    private static Map<String, Object> read(SQLiteDatabase db, String id) throws Failure {
        try (Cursor cursor = db.rawQuery("SELECT id, revision, payload FROM guest", (String[]) null)) {
            if (cursor.getCount() != 1 || !cursor.moveToFirst() || !id.equals(cursor.getString(0))) {
                throw new Failure("damaged");
            }
            Map<String, Object> result = new HashMap<>();
            result.put("guest", id);
            result.put("revision", cursor.getLong(1));
            result.put("payload", cursor.getString(2));
            return result;
        }
    }

    private static long save(SQLiteDatabase db, MethodCall call, Map<String, Object> row,
                             String id) throws Failure {
        Number expected = call.argument("revision");
        String payload = call.argument("payload");
        long current = (Long) row.get("revision");
        if (expected == null || current != expected.longValue() || payload == null) {
            throw new Failure("conflict");
        }
        db.execSQL("UPDATE guest SET payload=?, revision=revision+1, epoch=epoch+1 WHERE id=? AND revision=?",
                new Object[]{payload, id, current});
        return current + 1;
    }
}
