package eatland.client;

import android.database.Cursor;
import net.zetetic.database.sqlcipher.SQLiteDatabase;
import org.json.JSONArray;
import org.json.JSONObject;
import java.util.UUID;
import java.util.LinkedHashMap;
import java.util.Map;
import eatland.client.MainActivity.Failure;

/** All calls run inside CipherStore's guest transaction. No arbitrary SQL from Flutter. */
final class Kitchen {
    private static String today() {
        return new java.text.SimpleDateFormat("yyyy-MM-dd", java.util.Locale.US).format(new java.util.Date());
    }

    private static String date(String value) throws Failure {
        java.text.SimpleDateFormat fmt = new java.text.SimpleDateFormat("yyyy-MM-dd", java.util.Locale.US);
        fmt.setLenient(false);
        java.util.Date parsed = fmt.parse(value,new java.text.ParsePosition(0));
        check(parsed != null && value.equals(fmt.format(parsed)));
        return value;
    }

    static JSONObject readRow(SQLiteDatabase db, String sql, String... args) throws Exception {
        try (Cursor c = db.rawQuery(sql,args)) {
            check(c.moveToFirst());
            return new JSONObject(c.getString(0));
        }
    }

    static JSONObject edition(SQLiteDatabase db,String version) throws Exception {
        JSONObject recipe = readRow(db,"SELECT data FROM edition WHERE id=?",version);
        for (String child : new String[]{"ingredient","step"}) {
            JSONArray values = new JSONArray();
            boolean items = child.equals("ingredient");
            try (Cursor c = db.rawQuery("SELECT data FROM "+child+" WHERE version=? ORDER BY idx",new String[]{version})) {
                while (c.moveToNext()) values.put(items ? new JSONObject(c.getString(0)) : c.getString(0));
            }
            recipe.put(items ? "items" : "steps",values);
        }
        return recipe;
    }

    private static void meal(SQLiteDatabase db,String guest,JSONObject row,long rev,int capacity,String action) throws Exception {
        String id = row.getString("id"), version = uuid(row.getString("version"));
        String day = date(row.getString("day"));
        check(row.getString("slot").matches("Завтрак|Обед|Ужин|Перекус"));
        long portions = Cooking.integer(row,"portions");
        check(portions>0 && portions<=1000);
        JSONArray takes = null;
        check(action.matches("plan|delete|cook"));
        row.remove("recipe");
        row.remove("receipt");
        row.put("status","plan");
        if (rev==1) {
            check(action.equals("plan"));
            JSONObject recipe = readRow(db,"SELECT data FROM recipe WHERE version=? AND guest=?",version,guest);
            check(!recipe.optBoolean("deleted") && !recipe.optBoolean("archived"));
        } else {
            JSONObject old = readRow(db,"SELECT data FROM meal WHERE id=? AND guest=?",id,guest);
            check(old.getString("status").equals("plan") && version.equals(old.getString("version")));
            row.put("created",old.getLong("created"));
            if (!action.equals("plan")) {
                check(day.equals(old.getString("day")) && row.getString("slot").equals(old.getString("slot"))
                        && row.getInt("portions")==old.getInt("portions"));
                if (action.equals("cook")) {
                    takes = Cooking.verified(db,guest,old,row.optJSONArray("takes"),today());
                }
                row.put("status",action);
            }
        }
        if (action.equals("cook")) {
            JSONArray receipt = new JSONArray();
            check(takes.length()>0);
            for (int i=0;i<takes.length();i++) {
                JSONObject take = takes.getJSONObject(i);
                String key = uuid(take.getString("id"));
                JSONObject lot = readRow(db,"SELECT data FROM lot WHERE id=? AND guest=?",key,guest);
                long amount = take.getLong("amount"), remaining = lot.getLong("remaining");
                String expiry = date(lot.getString("expiry"));
                check(amount>0 && amount<=remaining && take.getLong("rev")==lot.getLong("rev"));
                check(expiry.compareTo(day)>=0 && expiry.compareTo(today())>=0);
                check(scalar(db,"SELECT count(*) FROM ingredient WHERE version=? AND product=?",version,lot.getString("product"))>0);
                receipt.put(new JSONObject(lot.toString()).put("remaining",amount));
                long next = lot.getLong("rev")+1;
                lot.put("remaining",remaining-amount).put("rev",next).put("updated",row.getLong("updated"))
                        .put("event",new JSONObject().put("id",UUID.randomUUID().toString())
                        .put("operation",UUID.randomUUID().toString()).put("origin","meal")
                        .put("meal",id).put("type","Расход").put("delta",-amount));
                stock(db,guest,lot,next,capacity);
            }
            row.put("receipt",receipt);
        }
        row.remove("takes");
        db.execSQL(rev==1 ? "INSERT INTO meal(rev,version,data,id,guest) VALUES(?,?,?,?,?)"
                : "UPDATE meal SET rev=?,version=?,data=? WHERE id=? AND guest=?",
                new Object[]{rev,version,row.toString(),id,guest});
        db.execSQL("INSERT INTO meal_history VALUES(?,?,?)",new Object[]{id,rev,row.toString()});
    }

    private static final String[] SCHEMA = {
        "CREATE TRIGGER one_guest BEFORE INSERT ON guest WHEN EXISTS(SELECT 1 FROM guest) BEGIN SELECT RAISE(ABORT,'scope'); END",
        "CREATE TABLE product(id TEXT PRIMARY KEY NOT NULL, guest TEXT NOT NULL REFERENCES guest(id), rev INTEGER NOT NULL CHECK(rev>0), name TEXT NOT NULL, data TEXT NOT NULL)",
        "CREATE INDEX product_name ON product(guest,name)",
        "CREATE TABLE recipe(id TEXT PRIMARY KEY NOT NULL, guest TEXT NOT NULL REFERENCES guest(id), rev INTEGER NOT NULL CHECK(rev>0), version TEXT NOT NULL REFERENCES edition(id) DEFERRABLE INITIALLY DEFERRED, data TEXT NOT NULL)",
        "CREATE UNIQUE INDEX current_edition ON recipe(version)",
        "CREATE INDEX recipe_page ON recipe(guest,id)",
        "CREATE TABLE edition(id TEXT PRIMARY KEY NOT NULL, recipe TEXT NOT NULL REFERENCES recipe(id), data TEXT NOT NULL)",
        "CREATE INDEX history ON edition(recipe)",
        "CREATE TABLE ingredient(version TEXT NOT NULL REFERENCES edition(id), idx INTEGER NOT NULL, product TEXT NOT NULL REFERENCES product(id), data TEXT NOT NULL, PRIMARY KEY(version,idx))",
        "CREATE INDEX usage ON ingredient(product)",
        "CREATE TABLE step(version TEXT NOT NULL REFERENCES edition(id), idx INTEGER NOT NULL, data TEXT NOT NULL, PRIMARY KEY(version,idx))",
        "CREATE TABLE favorite(recipe TEXT PRIMARY KEY NOT NULL REFERENCES recipe(id))",
        "CREATE TABLE lot(id TEXT PRIMARY KEY NOT NULL, guest TEXT NOT NULL REFERENCES guest(id), rev INTEGER NOT NULL CHECK(rev>0), product TEXT NOT NULL REFERENCES product(id), remaining INTEGER NOT NULL CHECK(remaining BETWEEN 0 AND 999999999999999), expiry TEXT, data TEXT NOT NULL)",
        "CREATE INDEX lot_page ON lot(guest,id)",
        "CREATE INDEX lot_product ON lot(product)",
        "CREATE INDEX product_page ON product(guest,id)",
        "CREATE INDEX stock ON lot(guest,product,remaining)",
        "CREATE INDEX freshness ON lot(guest,expiry)",
        "CREATE TABLE movement(id TEXT PRIMARY KEY NOT NULL, guest TEXT NOT NULL REFERENCES guest(id), operation TEXT NOT NULL, lot TEXT NOT NULL REFERENCES lot(id), rev INTEGER NOT NULL, delta INTEGER NOT NULL, data TEXT NOT NULL, UNIQUE(guest,operation), UNIQUE(lot,rev))",
        "CREATE TABLE setting(id TEXT PRIMARY KEY NOT NULL, guest TEXT NOT NULL UNIQUE REFERENCES guest(id), rev INTEGER NOT NULL CHECK(rev>0), data TEXT NOT NULL)"
    };

    static void migrate(SQLiteDatabase db) {
        for (String statement : SCHEMA) db.execSQL(statement);
    }

    private static long scalar(SQLiteDatabase db, String sql, String... args) {
        try (Cursor c = db.rawQuery(sql, args)) {
            return c.moveToFirst() ? c.getLong(0) : 0;
        }
    }

    private static void check(boolean ok) throws Failure {
        if (!ok) throw new Failure("conflict");
    }

    private static String uuid(String value) throws Failure {
        check(UUID.fromString(value).toString().equals(value));
        return value;
    }

    // The channel never dispatches a raw row directly to execute(). Bind the
    // exact serialized request, including guest, row, expected revisions and day.
    private static JSONObject latest(SQLiteDatabase db, String guest) throws Exception {
        try (Cursor c = db.rawQuery("SELECT token,kind,state,base FROM kitchen_intent WHERE guest=? ORDER BY seq DESC LIMIT 1",
                new String[]{guest})) {
            if (!c.moveToFirst()) return new JSONObject().put("token","");
            return new JSONObject().put("token",c.getString(0)).put("kind",c.getString(1))
                    .put("state",c.getString(2)).put("base",c.getLong(3));
        }
    }

    private static void validate(JSONObject command, String guest, long epoch) throws Exception {
        check(guest.equals(command.getString("scope")));
        check(Cooking.integer(command,"base")==epoch);
        String table=command.getString("table");
        check(table.matches("meal|lot|product|recipe|setting"));
        if (command.optBoolean("purchase")) check(table.equals("lot"));
        if (table.equals("meal") || command.optBoolean("purchase")) {
            check(Cooking.integer(command,"epoch")==epoch && today().equals(command.getString("today")));
        }
    }

    // First transaction, including migration and scope verification in CipherStore.
    // null means newly reserved. Existing tokens can never authorize a second run.
    static String begin(SQLiteDatabase db, String guest, String request, int capacity) throws Exception {
        JSONObject command = new JSONObject(request);
        check(scalar(db,"SELECT count(*) FROM guest WHERE id=?",guest)==1);
        String table = command.getString("table");
        if (!command.has("row")) {
            if (table.equals("clock")) {
                JSONObject clock = new JSONObject(execute(db,guest,request,capacity));
                return clock.put("last",latest(db,guest)).toString();
            }
            if (table.equals("settle")) {
                // Fence a stranded reservation. Never execute it during recovery.
                String token=uuid(command.getString("token"));
                check(guest.equals(command.getString("scope")));
                check(token.equals(latest(db,guest).getString("token")));
                db.execSQL("UPDATE kitchen_intent SET state='aborted' WHERE guest=? AND token=? AND state='pending'",
                        new Object[]{guest,token});
                return latest(db,guest).toString();
            }
            if (table.equals("receipt")) {
                String token=uuid(command.getString("token"));
                check(guest.equals(command.getString("scope")));
                JSONObject reply=new JSONObject().put("token",token);
                try (Cursor c=db.rawQuery("SELECT state,body=?,base FROM kitchen_intent WHERE guest=? AND token=?",
                        new String[]{command.getString("body"),guest,token})) {
                    if (!c.moveToFirst()) return reply.put("state","absent").toString();
                    check(c.getInt(1)==1);
                    return reply.put("state",c.getString(0)).put("base",c.getLong(2)).toString();
                }
            }
            return execute(db,guest,request,capacity);
        }
        String token=uuid(command.getString("token"));
        check(guest.equals(command.getString("scope")));
        try (Cursor c=db.rawQuery("SELECT body=?,state,result FROM kitchen_intent WHERE guest=? AND token=?",
                new String[]{request,guest,token})) {
            if (c.moveToFirst()) {
                check(c.getInt(0)==1 && "applied".equals(c.getString(1)));
                return c.getString(2);
            }
        }
        long epoch=scalar(db,"SELECT epoch FROM guest WHERE id=?",guest);
        validate(command,guest,epoch);
        JSONObject last=latest(db,guest);
        check(command.getString("previous").equals(last.getString("token")));
        check(!"pending".equals(last.optString("state")));
        String kind=command.optBoolean("purchase") ? "buy" :
                table.equals("meal") ? command.getString("action") : table;
        db.execSQL("INSERT INTO kitchen_intent(guest,token,kind,body,base,state) VALUES(?,?,?,?,?,'pending')",
                new Object[]{guest,token,kind,request,epoch});
        return null;
    }

    static String finish(SQLiteDatabase db, String guest, String request, int capacity) throws Exception {
        db.beginTransaction();
        try {
            JSONObject command=new JSONObject(request);
            String token=uuid(command.getString("token"));
            long epoch=scalar(db,"SELECT epoch FROM guest WHERE id=?",guest);
            validate(command,guest,epoch);
            check(scalar(db,"SELECT count(*) FROM kitchen_intent WHERE guest=? AND token=? AND body=? AND state='pending'",
                    guest,token,request)==1);
            // execute rechecks row revision, FEFO, profile, preview and lot revisions.
            String result=execute(db,guest,request,capacity);
            db.execSQL("UPDATE kitchen_intent SET result=?,state='applied' WHERE guest=? AND token=? AND state='pending'",
                    new Object[]{result,guest,token});
            check(scalar(db,"SELECT changes()")==1);
            db.setTransactionSuccessful();
            return result;
        } finally { db.endTransaction(); }
    }

    static String execute(SQLiteDatabase db, String guest, String request, int capacity) throws Exception {
        JSONObject command = new JSONObject(request);
        String table = command.getString("table");
        check(table.matches("product|recipe|lot|movement|setting|meal|clock"));
        check(scalar(db,"SELECT count(*) FROM guest WHERE id=?",guest)==1);
        long epoch = scalar(db,"SELECT epoch FROM guest WHERE id=?",guest);
        if (table.equals("clock")) return new JSONObject().put("epoch",epoch)
                .put("profile",scalar(db,"SELECT revision FROM guest WHERE id=?",guest)).toString();
        if (!command.has("row")) return page(db, guest, table, command);
        check(!table.equals("movement"));
        JSONObject row = command.getJSONObject("row");
        String id = uuid(row.getString("id"));
        long rev = scalar(db,"SELECT rev FROM "+table+" WHERE guest=? AND id=?",guest,id);
        check(rev == Cooking.integer(row,"rev"));
        row.put("rev", ++rev);
        long now = System.currentTimeMillis();
        row.put("updated", now);
        if (rev == 1) row.put("created",now);
        boolean purchase = command.optBoolean("purchase");
        if (table.equals("meal") || purchase) {
            check(Cooking.integer(command,"epoch")==epoch && today().equals(command.getString("today")));
        }
        if (table.equals("meal")) {
            meal(db,guest,row,rev,capacity,command.getString("action"));
        } else if (table.equals("lot")) {
            if (purchase) {
                check(rev==1 && date(row.getString("expiry")).compareTo(today())>=0);
                row.getJSONObject("event").put("origin","shopping");
            }
            stock(db, guest, row, rev, capacity);
        } else if (table.equals("recipe")) {
            recipe(db, guest, row, rev, command.optBoolean("edit"));
        } else if (table.equals("product")) {
            if (row.optBoolean("deleted") && scalar(db,"SELECT count(*) FROM lot WHERE product=? AND remaining>0",id)>0)
                throw new Failure("stock");
            Object[] args = {rev,row.getString("normalized"),row.toString(),id,guest};
            db.execSQL(rev==1 ? "INSERT INTO product(rev,name,data,id,guest) VALUES(?,?,?,?,?)"
                    : "UPDATE product SET rev=?,name=?,data=? WHERE id=? AND guest=?",args);
        } else {
            db.execSQL(rev==1 ? "INSERT INTO setting(rev,data,id,guest) VALUES(?,?,?,?)"
                    : "UPDATE setting SET rev=?,data=? WHERE id=? AND guest=?",new Object[]{rev,row.toString(),id,guest});
        }
        db.execSQL("UPDATE guest SET epoch=epoch+1 WHERE id=?",new Object[]{guest});
        return row.toString();
    }

    private static void recipe(SQLiteDatabase db, String guest, JSONObject row, long rev, boolean edit) throws Exception {
        String id = row.getString("id");
        boolean starred = row.optBoolean("favorite");
        row.remove("favorite");
        JSONArray items = row.getJSONArray("items");
        JSONArray steps = row.getJSONArray("steps");
        row.remove("items");
        row.remove("steps");
        if (edit) row.put("version",UUID.randomUUID().toString());
        String version = uuid(row.getString("version"));
        if (!edit) check(scalar(db,"SELECT count(*) FROM recipe WHERE id=? AND version=?",id,version)==1);
        db.execSQL(rev==1 ? "INSERT INTO recipe(rev,version,data,id,guest) VALUES(?,?,?,?,?)"
                : "UPDATE recipe SET rev=?,version=?,data=? WHERE id=? AND guest=?",
                new Object[]{rev,version,row.toString(),id,guest});
        if (edit) {
            check(items.length()>0 && steps.length()>0);
            db.execSQL("INSERT INTO edition VALUES(?,?,?)",new Object[]{version,id,row.toString()});
            for(int i=0;i<items.length();i++) {
                JSONObject item=items.getJSONObject(i);
                check(item.getString("product").equals(item.getJSONObject("facts").getString("id")));
                uuid(item.getString("id"));
                check(item.getLong("amount")>0 && item.getLong("amount")<=999999999999999L);
                check(!item.getString("unit").equals("шт") || item.getLong("amount")%1000000==0);
                db.execSQL("INSERT INTO ingredient VALUES(?,?,?,?)",
                        new Object[]{version,i,uuid(item.getString("product")),item.toString()});
            }
            for(int i=0;i<steps.length();i++) db.execSQL("INSERT INTO step VALUES(?,?,?)",
                    new Object[]{version,i,steps.getString(i)});
        }
        db.execSQL("DELETE FROM favorite WHERE recipe=?",new Object[]{id});
        if (starred) db.execSQL("INSERT INTO favorite VALUES(?)",new Object[]{id});
        row.put("favorite",starred).put("items",items).put("steps",steps);
    }

    private static void stock(SQLiteDatabase db,String guest,JSONObject row,long rev,int capacity) throws Exception {
        String id=row.getString("id"), product=uuid(row.getString("product"));
        JSONObject event=(JSONObject)row.remove("event");
        long old=0;
        if(rev>1) {
            try(Cursor c=db.rawQuery("SELECT remaining,product,data FROM lot WHERE id=?",new String[]{id})) {
                check(c.moveToFirst() && product.equals(c.getString(1)));
                old=c.getLong(0);
                JSONObject original=new JSONObject(c.getString(2));
                check(original.getString("unit").equals(row.getString("unit")) &&
                        original.getLong("initial")==row.getLong("initial"));
            }
        }
        long next=row.getLong("remaining");
        check(next>=0 && next<=999999999999999L && (rev>1 || (next>0 && next==row.getLong("initial"))));
        check(next-old==event.getLong("delta"));
        String kind=event.getString("type");
        check(rev==1 ? kind.equals("Добавление") :
                kind.equals("Корректировка") || (kind.equals("Пополнение") && next>old)
                || ((kind.equals("Расход") || kind.equals("Порча")) && next<old));
        check(!row.getString("unit").equals("шт") || next%1000000==0);
        String operation=uuid(event.getString("operation"));
        check(scalar(db,"SELECT count(*) FROM movement WHERE guest=? AND operation=?",guest,operation)==0);
        if(next>0 && old==0) {
            try (Cursor c = db.rawQuery("SELECT data FROM product WHERE id=? AND guest=?",new String[]{product,guest})) {
                check(c.moveToFirst() && !new JSONObject(c.getString(0)).optBoolean("deleted"));
            }
            if(scalar(db,"SELECT count(*) FROM lot WHERE guest=? AND product=? AND remaining>0",guest,product)==0 &&
                    scalar(db,"SELECT count(DISTINCT product) FROM lot WHERE guest=? AND remaining>0",guest)>=capacity)
                throw new Failure("limit");
        }
        db.execSQL(rev==1 ? "INSERT INTO lot(rev,product,remaining,expiry,data,id,guest) VALUES(?,?,?,?,?,?,?)"
                : "UPDATE lot SET rev=?,product=?,remaining=?,expiry=?,data=? WHERE id=? AND guest=?",
                new Object[]{rev,product,next,row.optString("expiry"),row.toString(),id,guest});
        event.put("lot",id).put("rev",rev).put("unit",row.getString("unit")).put("time",row.getLong("updated")).put("source",event.optString("origin","manual"));
        db.execSQL("INSERT INTO movement VALUES(?,?,?,?,?,?,?)",
                new Object[]{uuid(event.getString("id")),guest,operation,id,rev,next-old,event.toString()});
    }

    private static String page(SQLiteDatabase db,String guest,String table,JSONObject command) throws Exception {
        boolean history=table.equals("movement"), recipes=table.equals("recipe");
        String sql=recipes ? "SELECT r.data,r.version,f.recipe FROM recipe r LEFT JOIN favorite f ON f.recipe=r.id WHERE r.guest=? ORDER BY r.id"
                : "SELECT data FROM "+table+" WHERE guest=?"+(history?" AND lot=? ORDER BY rev DESC":" ORDER BY id");
        String[] args=history?new String[]{guest,uuid(command.getString("lot"))}:new String[]{guest};
        Map<String,JSONObject> rows=new LinkedHashMap<>();
        try(Cursor c=db.rawQuery(sql+" LIMIT 64 OFFSET "+Math.max(0,command.optInt("offset")),args)) {
            while(c.moveToNext()) {
                JSONObject row=new JSONObject(c.getString(0));
                if(recipes) row.put("favorite",!c.isNull(2)).put("items",new JSONArray()).put("steps",new JSONArray());
                if (table.equals("meal")) row.put("recipe",edition(db,row.getString("version")));
                rows.put(recipes?c.getString(1):row.getString("id"),row);
            }
        }
        if(recipes && !rows.isEmpty()) {
            String[] ids=rows.keySet().toArray(new String[0]);
            String params=android.text.TextUtils.join(",",java.util.Collections.nCopies(ids.length,"?"));
            for(String child:new String[]{"ingredient","step"}) {
                boolean items=child.equals("ingredient");
                String query="SELECT version,data FROM "+child+" WHERE version IN ("+params+") ORDER BY version,idx";
                try(Cursor c=db.rawQuery(query,ids)) {
                    while(c.moveToNext()) rows.get(c.getString(0)).getJSONArray(items?"items":"steps")
                            .put(items?new JSONObject(c.getString(1)):c.getString(1));
                }
            }
        }
        return new JSONArray(rows.values()).toString();
    }
}
