package eatland.client;

import org.json.JSONObject;
import org.json.JSONArray;
import android.app.Activity;
import android.app.Instrumentation;
import android.database.Cursor;
import android.os.Bundle;

import net.zetetic.database.sqlcipher.SQLiteDatabase;
import android.database.sqlite.SQLiteException;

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
                db.execSQL("ALTER TABLE guest ADD COLUMN revision INTEGER NOT NULL DEFAULT 0");
                db.setVersion(2);
                db.execSQL("PRAGMA foreign_keys=ON");
                db.beginTransaction();
                try {
                    CipherStore.migrate(db,id,false);
                } finally { db.endTransaction(); }
                require(db.getVersion()==2);
                db.beginTransaction();
                try {
                    CipherStore.migrate(db, id, false);
                    db.setTransactionSuccessful();
                } finally {
                    db.endTransaction();
                }
                require(db.getVersion() == 3);
                kitchen(db,id,marker);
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
                for(String table:new String[]{"product","recipe","lot","movement"}) {
                    JSONObject query=new JSONObject().put("table",table);
                    if(table.equals("movement")) query.put("lot",lotId);
                    JSONArray records=new JSONArray(Kitchen.execute(db,id,query.toString(),10));
                    require(records.length()==1);
                    if(table.equals("recipe")) require(records.getJSONObject(0).getJSONArray("steps").getString(0).equals(marker));
                    if(table.equals("lot")) require(records.getJSONObject(0).getLong("remaining")==1000000);
                }
                db.setVersion(4);
                try {
                    CipherStore.migrate(db, id, false);
                    throw new AssertionError();
                } catch (MainActivity.Failure expected) {
                    require("schema".equals(expected.code) && db.getVersion() == 4);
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

    private final String lotId=UUID.randomUUID().toString();

    private static JSONObject fresh() throws Exception {
        return new JSONObject().put("id",UUID.randomUUID().toString()).put("rev",0);
    }

    private static JSONObject save(SQLiteDatabase db,String guest,String table,JSONObject row) throws Exception {
        JSONObject cmd=new JSONObject().put("table",table).put("row",row).put("edit",true);
        db.beginTransaction();
        try {
            JSONObject saved=new JSONObject(Kitchen.execute(db,guest,cmd.toString(),10));
            db.setTransactionSuccessful();
            return saved;
        } finally { db.endTransaction(); }
    }

    private static JSONObject saveDirect(SQLiteDatabase db, String id, String table, JSONObject row, int limit) throws Exception {
        String request=new JSONObject().put("table",table).put("row",row).toString();
        return new JSONObject(Kitchen.execute(db,id,request,limit));
    }

    private void kitchen(SQLiteDatabase db,String id,String marker) throws Exception {
        JSONObject product=save(db,id,"product",fresh().put("normalized",marker));
        String key=product.getString("id");
        JSONObject ingredient=fresh().put("product",key).put("facts",product).put("amount",1000000).put("unit","г");
        save(db,id,"recipe",fresh().put("items",new JSONArray().put(ingredient))
                .put("steps",new JSONArray().put(marker)).put("favorite",true));
        JSONObject event=fresh().put("operation",UUID.randomUUID().toString())
                .put("type","Добавление").put("delta",1000000);
        JSONObject lot=fresh().put("id",lotId).put("product",key).put("unit","г")
                .put("initial",1000000).put("remaining",1000000).put("event",event);
        JSONObject saved=save(db,id,"lot",lot);
        for(int i=0;i<3;i++) {
            try {
                if(i==0) save(db,id,"lot",lot);
                if(i==1) save(db,UUID.randomUUID().toString(),"product",product);
                if(i==2) save(db,id,"lot",saved.put("remaining",0).put("event",event.put("type","Расход").put("delta",-1000000)));
                throw new AssertionError();
            } catch(MainActivity.Failure expected) { require("conflict".equals(expected.code)); }
        }
        db.beginTransaction();
        try {
            for(int i=2;i<=201;i++) {
                String productId=saveDirect(db,id,"product",fresh().put("normalized","fixture"+i),200).getString("id");
                JSONObject added=fresh().put("product",productId).put("unit","г")
                        .put("remaining",1).put("initial",1)
                        .put("event",fresh().put("type","Добавление").put("operation",UUID.randomUUID().toString()).put("delta",1));
                if(i==11 || i==201) {
                    try {
                        saveDirect(db,id,"lot",added,i-1);
                        throw new AssertionError();
                    } catch(MainActivity.Failure full) { require("limit".equals(full.code)); }
                }
                if(i<=200) saveDirect(db,id,"lot",added,i<=10?10:200);
            }
            // Downgrading must allow spending an existing position.
            JSONObject spend=new JSONObject(saved.toString()).put("event",fresh().put("type","Расход")
                    .put("operation",UUID.randomUUID().toString()).put("delta",-1000000));
            require(saveDirect(db,id,"lot",spend,10).getLong("remaining")==0);
        } finally { db.endTransaction(); }
        // Force failure after the lot update, by reusing the event primary key.
        event.put("operation",UUID.randomUUID().toString());
        try {
            save(db,id,"lot",saved);
            throw new AssertionError();
        } catch(SQLiteException expected) { require(db.getVersion()==3); }
    }

    private static void scan(File dir, String marker) throws Exception {
        byte[] control=marker.getBytes(StandardCharsets.UTF_8);
        require(new String(control,StandardCharsets.ISO_8859_1).contains(marker));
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
