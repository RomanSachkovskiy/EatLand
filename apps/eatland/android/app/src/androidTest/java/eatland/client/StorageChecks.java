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
        String marker = new JSONObject().put("preferences",new JSONObject()).put("fixture",UUID.randomUUID().toString()).toString();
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
                Kitchen.migrate(db);
                db.setVersion(3);
                db.execSQL("INSERT INTO setting VALUES(?,?,?,?)",new Object[]{UUID.randomUUID().toString(),id,1,marker});
                db.beginTransaction();
                try { CipherStore.migrate(db,id,false); }
                finally { db.endTransaction(); }
                require(db.getVersion()==3);
                db.beginTransaction();
                try {
                    CipherStore.migrate(db, id, false);
                    CipherStore.migrate(db, id, false);
                    db.setTransactionSuccessful();
                } finally {
                    db.endTransaction();
                }
                require(db.getVersion() == 5);
                try(Cursor c=db.rawQuery("SELECT data FROM setting",(String[]) null)) {
                    require(c.moveToFirst() && marker.equals(c.getString(0)));
                }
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
                for(String table:new String[]{"product","recipe","lot","movement","meal"}) {
                    JSONObject query=new JSONObject().put("table",table);
                    if(table.equals("movement")) query.put("lot",lotId);
                    JSONArray records=new JSONArray(Kitchen.execute(db,id,query.toString(),10));
                    require(records.length()==(table.equals("lot")||table.equals("movement")?2:1));
                    if(table.equals("recipe")) require(records.getJSONObject(0).getJSONArray("steps").getString(0).equals(marker));
                    if(table.equals("lot")) require(records.getJSONObject(0).getLong("remaining")+records.getJSONObject(1).getLong("remaining")==500000);
                    if(table.equals("meal")) require(records.getJSONObject(0).getString("status").equals("cook"));
                }
                reopened(db,id);
                cookingChecks(db,id);
                db.setVersion(6);
                try {
                    CipherStore.migrate(db, id, false);
                    throw new AssertionError();
                } catch (MainActivity.Failure expected) {
                    require("schema".equals(expected.code) && db.getVersion() == 6);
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
        JSONObject product=save(db,id,"product",fresh().put("normalized",marker).put("name",marker));
        String key=product.getString("id");
        JSONObject ingredient=fresh().put("product",key).put("facts",product).put("amount",1000000).put("unit","г");
        JSONObject recipe=save(db,id,"recipe",fresh().put("portions",1).put("items",new JSONArray().put(ingredient))
                .put("steps",new JSONArray().put(marker)).put("favorite",true));
        JSONObject event=fresh().put("operation",UUID.randomUUID().toString())
                .put("type","Добавление").put("delta",1000000);
        JSONObject lot=fresh().put("id",lotId).put("product",key).put("expiry","2099-12-31").put("unit","г")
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
        } catch(SQLiteException expected) { require(db.getVersion()==5); }
        plan(db,id,recipe,saved);
    }

    private static JSONObject submit(SQLiteDatabase db,String id,JSONObject cmd) throws Exception {
        db.beginTransaction();
        try {
            JSONObject result = new JSONObject(Kitchen.execute(db,id,cmd.toString(),10));
            db.setTransactionSuccessful();
            return result;
        } finally { db.endTransaction(); }
    }

    private static void conflict(SQLiteDatabase db,String id,JSONObject cmd) throws Exception {
        try {
            submit(db,id,cmd);
            throw new AssertionError();
        } catch (MainActivity.Failure expected) { require("conflict".equals(expected.code)); }
    }

    private static String reserve(SQLiteDatabase db,String guest,String request) throws Exception {
        db.beginTransaction();
        try {
            String result=Kitchen.begin(db,guest,request,10);
            db.setTransactionSuccessful();
            return result;
        } finally { db.endTransaction(); }
    }

    private static JSONObject head(SQLiteDatabase db,String guest) throws Exception {
        return new JSONObject(reserve(db,guest,"{\"table\":\"clock\"}")).getJSONObject("last");
    }

    private static String bind(SQLiteDatabase db,String guest,JSONObject cmd) throws Exception {
        return new JSONObject(cmd.toString()).put("scope",guest).put("token",UUID.randomUUID().toString())
                .put("base",epoch(db,guest)).put("previous",head(db,guest).getString("token")).toString();
    }

    private static void rejected(SQLiteDatabase db,String guest,String body) throws Exception {
        try {
            reserve(db,guest,body);
            throw new AssertionError();
        } catch (MainActivity.Failure expected) { require("conflict".equals(expected.code)); }
    }

    private static String settle(SQLiteDatabase db,String guest,String body) throws Exception {
        String token=new JSONObject(body).getString("token");
        return reserve(db,guest,new JSONObject().put("table","settle").put("scope",guest)
                .put("token",token).toString());
    }

    private static String replayed(SQLiteDatabase db,String guest,String body) throws Exception {
        String before=state(db);
        require(reserve(db,guest,body)==null);
        String rival=new JSONObject(body).put("token",UUID.randomUUID().toString()).toString();
        rejected(db,guest,rival);
        rejected(db,guest,body);
        JSONObject altered=new JSONObject(body);
        altered.getJSONObject("row").put("rev",99);
        rejected(db,guest,altered.toString());
        try {
            Kitchen.finish(db,guest,altered.toString(),10);
            throw new AssertionError();
        } catch (MainActivity.Failure expected) { require("conflict".equals(expected.code)); }
        require(before.equals(state(db)));
        String result=Kitchen.finish(db,guest,body,10);
        String after=state(db);
        require(!after.equals(before));
        require(result.equals(reserve(db,guest,body)));
        rejected(db,guest,rival);
        rejected(db,guest,new JSONObject(body).put("edit",true).toString());
        rejected(db,UUID.randomUUID().toString(),body);
        require(after.equals(state(db)));
        return result;
    }

    private String completed, interrupted;

    private void reopened(SQLiteDatabase db,String guest) throws Exception {
        String before=state(db);
        require(head(db,guest).getString("state").equals("pending"));
        require(new JSONObject(settle(db,guest,interrupted)).getString("state").equals("aborted"));
        rejected(db,guest,interrupted);
        try {
            Kitchen.finish(db,guest,interrupted,10);
            throw new AssertionError();
        } catch (MainActivity.Failure expected) { require("conflict".equals(expected.code)); }
        require(new JSONObject(reserve(db,guest,completed)).getString("status").equals("cook"));
        JSONObject query=new JSONObject().put("table","receipt").put("scope",guest)
                .put("token",new JSONObject(completed).getString("token")).put("body",completed);
        require(new JSONObject(reserve(db,guest,query.toString())).getString("state").equals("applied"));
        rejected(db,guest,query.put("body",interrupted).toString());
        require(before.equals(state(db)));

        // A newly authorized envelope still cannot reuse a cooked meal revision.
        JSONObject stale=new JSONObject(completed).put("epoch",epoch(db,guest));
        String retry=bind(db,guest,stale);
        require(reserve(db,guest,retry)==null);
        try {
            Kitchen.finish(db,guest,retry,10);
            throw new AssertionError();
        } catch (MainActivity.Failure expected) { require("conflict".equals(expected.code)); }
        settle(db,guest,retry);
        require(before.equals(state(db)));
    }

    private void plan(SQLiteDatabase db,String id,JSONObject recipe,JSONObject lot) throws Exception {
        String day = new java.text.SimpleDateFormat("yyyy-MM-dd",java.util.Locale.US).format(new java.util.Date());
        long epoch = new JSONObject(Kitchen.execute(db,id,"{\"table\":\"clock\"}",10)).getLong("epoch");
        JSONObject row = fresh().put("version",recipe.getString("version")).put("day",day)
                .put("slot","Обед").put("portions",1);
        JSONObject cmd = new JSONObject().put("table","meal").put("row",row).put("action","plan")
                .put("epoch",epoch).put("today",day);
        JSONObject meal = submit(db,id,cmd);
        JSONObject take = new JSONObject().put("id",lotId).put("rev",1).put("amount",1000000);
        cmd.put("action","cook").put("row",meal.put("takes",new JSONArray().put(take)));
        conflict(db,id,cmd);
        cmd.put("epoch",epoch+1);
        conflict(db,UUID.randomUUID().toString(),cmd);
        // Duplicate draws must fail before any withdrawal.
        meal.put("takes",new JSONArray().put(take).put(take));
        conflict(db,id,cmd);
        meal.put("takes",new JSONArray().put(take));
        completed=bind(db,id,cmd);
        require(new JSONObject(replayed(db,id,completed)).getString("status").equals("cook"));
        conflict(db,id,cmd);
        cmd.put("epoch",epoch+2);
        conflict(db,id,cmd);
        JSONObject bought = fresh().put("product",lot.getString("product")).put("initial",500000)
                .put("remaining",500000).put("unit","г").put("expiry","2099-12-31")
                .put("event",fresh().put("type","Добавление").put("delta",500000)
                .put("operation",UUID.randomUUID().toString()));
        cmd.put("table","lot").put("purchase",true).put("row",bought);
        String buy=bind(db,id,cmd);
        String initial=state(db);
        require(reserve(db,id,buy)==null);
        db.execSQL("CREATE TRIGGER stop_receipt BEFORE UPDATE OF result ON kitchen_intent BEGIN SELECT RAISE(ABORT,'test'); END");
        try {
            Kitchen.finish(db,id,buy,10);
            throw new AssertionError();
        } catch (SQLiteException expected) {
            require(initial.equals(state(db)) && head(db,id).getString("state").equals("pending"));
        } finally { db.execSQL("DROP TRIGGER stop_receipt"); }
        settle(db,id,buy);
        rejected(db,id,buy);
        replayed(db,id,bind(db,id,cmd));
        conflict(db,id,cmd);
        // Close the encrypted file after reservation, before the second transaction.
        JSONObject next=new JSONObject(cmd.toString()).put("epoch",epoch(db,id));
        next.getJSONObject("row").put("id",UUID.randomUUID().toString()).put("event",
                fresh().put("type","Добавление").put("delta",500000).put("operation",UUID.randomUUID().toString()));
        interrupted=bind(db,id,next);
        require(reserve(db,id,interrupted)==null);
        try(Cursor c=db.rawQuery("SELECT count(*),sum(delta) FROM movement",(String[]) null)) {
            require(c.moveToFirst() && c.getInt(0)==3 && c.getLong(1)==500000);
        }
    }

    private static long epoch(SQLiteDatabase db, String guest) throws Exception {
        return new JSONObject(Kitchen.execute(db,guest,"{\"table\":\"clock\"}",10)).getLong("epoch");
    }

    private static JSONObject ingredient(JSONObject p, long amount, String unit) throws Exception {
        return fresh().put("product",p.getString("id")).put("facts",p).put("unit",unit).put("amount",amount);
    }

    private static JSONObject supply(SQLiteDatabase db, String guest, JSONObject p, String unit,
                                     long amount, String expiry) throws Exception {
        return save(db,guest,"lot",fresh().put("product",p.getString("id")).put("unit",unit)
                .put("remaining",amount).put("initial",amount).put("expiry",expiry)
                .put("event",fresh().put("operation",UUID.randomUUID().toString())
                        .put("type","Добавление").put("delta",amount)));
    }

    private static JSONObject draw(JSONObject lot, long amount) throws Exception {
        return new JSONObject().put("id",lot.getString("id")).put("rev",lot.getLong("rev")).put("amount",amount);
    }

    private static JSONObject planned(SQLiteDatabase db, String guest, String day, String slot,
                                      JSONArray items) throws Exception {
        JSONObject recipe = save(db,guest,"recipe",fresh().put("portions",3).put("items",items)
                .put("steps",new JSONArray().put("test")));
        JSONObject row = fresh().put("version",recipe.getString("version")).put("day",day)
                .put("slot",slot).put("portions",1);
        JSONObject cmd = new JSONObject().put("table","meal").put("action","plan").put("row",row)
                .put("epoch",epoch(db,guest)).put("today",day);
        return cmd.put("row",submit(db,guest,cmd)).put("action","cook").put("epoch",epoch(db,guest));
    }

    private static String state(SQLiteDatabase db) {
        StringBuilder snapshot = new StringBuilder();
        for (String sql : new String[]{"SELECT epoch,revision,payload FROM guest",
                "SELECT rev,remaining,data FROM lot ORDER BY id", "SELECT rev,delta,data FROM movement ORDER BY id",
                "SELECT rev,version,data FROM meal ORDER BY id", "SELECT rev,meal,data FROM meal_history ORDER BY meal,rev"}) {
            try (Cursor c = db.rawQuery(sql,(String[]) null)) {
                while (c.moveToNext()) {
                    snapshot.append(c.getLong(0)).append('|').append(c.getString(1))
                            .append('|').append(c.getString(2)).append('\n');
                }
            }
        }
        return snapshot.toString();
    }

    private static void reject(SQLiteDatabase db, String guest, JSONObject cmd, JSONObject... takes) throws Exception {
        JSONArray array = new JSONArray();
        for (JSONObject take : takes) array.put(take);
        cmd.getJSONObject("row").put("takes",array);
        String before = state(db);
        conflict(db,guest,cmd);
        require(before.equals(state(db)));
    }

    private static void cookingChecks(SQLiteDatabase db, String guest) throws Exception {
        String day = new java.text.SimpleDateFormat("yyyy-MM-dd",java.util.Locale.US).format(new java.util.Date());
        JSONObject a = save(db,guest,"product",fresh().put("normalized","рис").put("name","Рис").put("known",true));
        JSONObject b = save(db,guest,"product",fresh().put("normalized","масло").put("name","Масло")
                .put("known",true).put("density",800000));
        JSONObject nut = save(db,guest,"product",fresh().put("normalized","орех").put("name","Орех")
                .put("known",true).put("allergens","ОРЕХ"));
        JSONObject early = supply(db,guest,a,"г",10000000,day);
        JSONObject late = supply(db,guest,a,"кг",1000000,"2099-12-31");
        JSONObject wrong = supply(db,guest,a,"мл",100000000,day);
        JSONObject expired = supply(db,guest,a,"г",100000000,"2000-01-01");
        JSONObject oil = supply(db,guest,b,"мл",100000000,day);
        JSONObject nuts = supply(db,guest,nut,"г",3000000,day);
        JSONObject blocked = planned(db,guest,day,"Завтрак",new JSONArray()
                .put(ingredient(a,30000000,"г")).put(ingredient(nut,3000000,"г")));
        JSONObject cmd = planned(db,guest,day,"Обед",new JSONArray()
                .put(ingredient(a,99000000,"г")).put(ingredient(a,1000000,"г"))
                .put(ingredient(b,100000000,"г")).put(ingredient(nut,3000000,"г").put("optional",true)));
        db.execSQL("UPDATE guest SET epoch=epoch+1,revision=revision+1,payload=?",
                new Object[]{"{\"preferences\":{\"allergens\":[\" орех \"]}}"});
        JSONObject first = draw(early,10000000), second = draw(late,23334), third = draw(oil,41666667);
        reject(db,guest,cmd,first,second,third); // stale epoch
        blocked.put("epoch",epoch(db,guest));
        reject(db,guest,blocked,first,draw(nuts,1000000)); // matching quantities, forbidden allergen
        cmd.put("epoch",epoch(db,guest));
        reject(db,guest,cmd);
        reject(db,guest,cmd,draw(early,1000000)); // audit example
        reject(db,guest,cmd,first,second); // omitted mandatory oil
        reject(db,guest,cmd,first,draw(late,23333),third);
        reject(db,guest,cmd,first,draw(late,23335),third);
        reject(db,guest,cmd,first,second,third,draw(nuts,1000000)); // optional
        reject(db,guest,cmd,draw(wrong,10000000),second,third);
        reject(db,guest,cmd,draw(expired,10000000),second,third);
        reject(db,guest,cmd,draw(late,33334),third); // ignores earlier FEFO
        reject(db,guest,cmd,first,second,draw(oil,41666667).put("rev",2));
        reject(db,guest,cmd,first,second,draw(oil,41666667).put("amount",41666667.5));
        JSONObject changed = save(db,guest,"product",new JSONObject(b.toString()).put("allergens","орех"));
        cmd.put("epoch",epoch(db,guest));
        reject(db,guest,cmd,first,second,third); // new allergen in current product
        save(db,guest,"product",changed.put("allergens",""));
        cmd.put("epoch",epoch(db,guest));
        cmd.getJSONObject("row").put("takes",new JSONArray().put(first).put(second).put(third));
        // Abort immediately after the first physical withdrawal.
        String untouched = state(db);
        db.execSQL("CREATE TRIGGER stop_first AFTER UPDATE OF remaining ON lot "
                + "WHEN NEW.remaining < OLD.remaining BEGIN SELECT RAISE(ABORT,'first'); END");
        try {
            submit(db,guest,cmd);
            throw new AssertionError();
        } catch (SQLiteException expected) {
            require(expected.getMessage().contains("first"));
            require(untouched.equals(state(db)));
        } finally { db.execSQL("DROP TRIGGER stop_first"); }
        // Fail late, after all three stock writes, movements and the meal update.
        db.execSQL("CREATE TRIGGER test_rollback BEFORE INSERT ON meal_history BEGIN SELECT RAISE(ABORT,'test'); END");
        String before = state(db);
        try {
            submit(db,guest,cmd);
            throw new AssertionError();
        } catch (SQLiteException expected) { require(before.equals(state(db))); }
        finally { db.execSQL("DROP TRIGGER test_rollback"); }
        JSONObject cooked = submit(db,guest,cmd);
        require(cooked.getString("status").equals("cook") && cooked.getJSONArray("receipt").length()==3);
        require(epoch(db,guest)==cmd.getLong("epoch")+1);
        for (JSONObject take : new JSONObject[]{first,second,third}) {
            try (Cursor c=db.rawQuery("SELECT remaining,rev FROM lot WHERE id=?",new String[]{take.getString("id")})) {
                long initial = take==first ? 10000000 : take==second ? 1000000 : 100000000;
                require(c.moveToFirst() && c.getLong(0)==initial-take.getLong("amount") && c.getLong(1)==2);
            }
        }
        reject(db,guest,cmd.put("epoch",epoch(db,guest)),first,second,third);

        // A prior eligible dish uses the first whole piece virtually. Cooking the
        // later dish must debit the next FEFO lot without touching the first one.
        JSONObject egg = save(db,guest,"product",fresh().put("normalized","яйцо").put("name","Яйцо")
                .put("known",true).put("piece",60000000));
        JSONObject earlier = supply(db,guest,egg,"шт",1000000,day);
        JSONObject later = supply(db,guest,egg,"шт",2000000,"2099-12-31");
        JSONArray half = new JSONArray().put(ingredient(egg,90000000,"г"));
        planned(db,guest,day,"Обед",half);
        JSONObject dinner = planned(db,guest,day,"Ужин",half);
        reject(db,guest,dinner,draw(earlier,1000000));
        reject(db,guest,dinner,draw(later,500000));
        dinner.getJSONObject("row").put("takes",new JSONArray().put(draw(later,1000000)));
        require(submit(db,guest,dinner).getString("status").equals("cook"));
        try (Cursor c=db.rawQuery("SELECT remaining,rev FROM lot WHERE product=? ORDER BY expiry",
                new String[]{egg.getString("id")})) {
            require(c.moveToFirst() && c.getLong(0)==1000000 && c.getLong(1)==1);
            require(c.moveToNext() && c.getLong(0)==1000000 && c.getLong(1)==2);
        }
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
