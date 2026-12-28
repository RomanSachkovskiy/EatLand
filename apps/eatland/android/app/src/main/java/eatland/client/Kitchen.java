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

    static String execute(SQLiteDatabase db, String guest, String request, int capacity) throws Exception {
        JSONObject command = new JSONObject(request);
        String table = command.getString("table");
        check(table.matches("product|recipe|lot|movement|setting"));
        check(scalar(db,"SELECT count(*) FROM guest WHERE id=?",guest)==1);
        if (!command.has("row")) return page(db, guest, table, command);
        check(!table.equals("movement"));
        JSONObject row = command.getJSONObject("row");
        String id = uuid(row.getString("id"));
        long rev = scalar(db,"SELECT rev FROM "+table+" WHERE guest=? AND id=?",guest,id);
        check(rev == row.getLong("rev"));
        row.put("rev", ++rev);
        long now = System.currentTimeMillis();
        row.put("updated", now);
        if (rev == 1) row.put("created",now);
        if (table.equals("lot")) {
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
        event.put("lot",id).put("rev",rev).put("unit",row.getString("unit")).put("time",row.getLong("updated")).put("source","manual");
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
