package eatland.client;

import android.database.Cursor;
import net.zetetic.database.sqlcipher.SQLiteDatabase;
import org.json.JSONArray;
import org.json.JSONObject;
import java.math.BigInteger;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.HashMap;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import java.util.TreeMap;
import eatland.client.MainActivity.Failure;

/** Rebuild the day's preview under CipherStore's write transaction. No writes here. */
final class Cooking {
    private static final long SCALE = 1_000_000;
    private static final List<String> SLOTS = Arrays.asList("Завтрак", "Обед", "Ужин", "Перекус");
    private final SQLiteDatabase db;
    private final String guest;
    private final Set<String> allergies = new HashSet<>(), exclusions = new HashSet<>();
    private final Map<String, List<JSONObject>> lots = new HashMap<>();
    private final Map<String, Long> remaining = new HashMap<>();

    private static void require(boolean valid) throws Failure {
        if (!valid) throw new Failure("conflict");
    }

    // JSONObject.getLong would silently truncate a fractional confirmation.
    static long integer(JSONObject object, String field) throws Exception {
        Object value = object.opt(field);
        require(value instanceof Integer || value instanceof Long);
        return ((Number)value).longValue();
    }

    private static String norm(String text) {
        return text.toLowerCase(Locale.ROOT).replace('ё','е')
                .replaceAll("[\\s\\p{Z}\\uFEFF\\u0085]+", " ").trim();
    }

    private static void preferences(JSONObject prefs, String key, Set<String> result) throws Exception {
        if (!prefs.has(key)) return;
        JSONArray values = prefs.getJSONArray(key);
        for (int i=0; i<values.length(); i++) result.add(norm(values.getString(i)));
    }

    private Cooking(SQLiteDatabase db, String guest, String cutoff) throws Exception {
        this.db = db;
        this.guest = guest;
        try (Cursor c = db.rawQuery("SELECT payload FROM guest WHERE id=?", new String[]{guest})) {
            require(c.moveToFirst());
            if (!c.isNull(0)) {
                JSONObject prefs = new JSONObject(c.getString(0)).getJSONObject("preferences");
                preferences(prefs, "allergens", allergies);
                preferences(prefs, "exclusions", exclusions);
            }
        }
        try (Cursor c = db.rawQuery("SELECT data FROM lot WHERE guest=? AND remaining>0 "
                + "AND expiry>=? ORDER BY expiry,id", new String[]{guest,cutoff})) {
            while (c.moveToNext()) {
                JSONObject lot = new JSONObject(c.getString(0));
                if (lot.isNull("expiry") || lot.getString("expiry").isEmpty()) continue;
                String product = lot.getString("product");
                lots.computeIfAbsent(product, k -> new ArrayList<>()).add(lot);
                remaining.put(lot.getString("id"), lot.getLong("remaining"));
            }
        }
    }

    private boolean allowed(JSONObject p) throws Exception {
        if (p.optBoolean("deleted") || exclusions.contains(norm(p.getString("name")))) return false;
        if (!p.optBoolean("known") && (!allergies.isEmpty() || !exclusions.isEmpty())) return false;
        for (String value : p.optString("allergens","").split(",")) {
            if (allergies.contains(norm(value))) return false;
        }
        return true;
    }

    /** Reduced fractions of raw millionths, never floating point. */
    private static final class Q implements Comparable<Q> {
        final BigInteger n, d;
        Q(long value) { this(BigInteger.valueOf(value), BigInteger.ONE); }
        Q(BigInteger n, BigInteger d) {
            if (d.signum() <= 0) throw new IllegalArgumentException();
            BigInteger gcd = n.gcd(d);
            this.n = n.divide(gcd);
            this.d = d.divide(gcd);
        }
        Q add(Q b) { return new Q(n.multiply(b.d).add(b.n.multiply(d)), d.multiply(b.d)); }
        Q subtract(Q b) { return new Q(n.multiply(b.d).subtract(b.n.multiply(d)), d.multiply(b.d)); }
        Q times(Q b) { return new Q(n.multiply(b.n), d.multiply(b.d)); }
        Q divide(Q b) { return new Q(n.multiply(b.d), d.multiply(b.n)); }
        public int compareTo(Q b) { return n.multiply(b.d).compareTo(b.n.multiply(d)); }
        long ceiling(long step) throws Failure {
            BigInteger s = BigInteger.valueOf(step);
            BigInteger divisor = d.multiply(s);
            BigInteger raw = n.add(divisor).subtract(BigInteger.ONE).divide(divisor).multiply(s);
            require(raw.signum()>0 && raw.bitLength()<63);
            return raw.longValue();
        }
    }

    private static int dimension(String unit) throws Failure {
        switch (unit) {
            case "мг": case "г": case "кг": return 0;
            case "мл": case "л": return 1;
            case "шт": return 2;
            default: throw new Failure("conflict");
        }
    }

    private static long factor(String unit) {
        if (unit.equals("кг")) return SCALE;
        if (unit.equals("г") || unit.equals("л")) return 1000;
        return 1;
    }

    // Micrograms per mg, ml or piece. Cross-dimension conversion needs both weights.
    private static long weight(int dimension, JSONObject facts) throws Exception {
        if (dimension == 0) return 1000;
        String key = dimension == 1 ? "density" : "piece";
        return facts.isNull(key) ? 0 : facts.getLong(key);
    }

    private static Q conversion(String from, String to, JSONObject facts) throws Exception {
        int a = dimension(from), b = dimension(to);
        Q ratio = new Q(factor(from)).divide(new Q(factor(to)));
        if (a == b) return ratio;
        long x = weight(a, facts), y = weight(b, facts);
        return x<=0 || y<=0 ? null : ratio.times(new Q(x)).divide(new Q(y));
    }

    private static final class Need {
        final String product, unit;
        final JSONObject facts;
        Q amount;
        Need(String product, String unit, JSONObject facts, Q amount) {
            this.product = product;
            this.unit = unit;
            this.facts = facts;
            this.amount = amount;
        }
    }

    private List<Need> requirements(JSONObject meal) throws Exception {
        JSONObject recipe = Kitchen.edition(db, meal.getString("version"));
        Q ratio = new Q(meal.getLong("portions")).divide(new Q(recipe.getLong("portions")));
        List<Need> needs = new ArrayList<>();
        JSONArray items = recipe.getJSONArray("items");
        for (int i=0; i<items.length(); i++) {
            JSONObject item = items.getJSONObject(i);
            if (item.optBoolean("optional")) continue;
            String product = item.getString("product"), unit = item.getString("unit");
            JSONObject facts = item.getJSONObject("facts");
            JSONObject current = Kitchen.readRow(db,"SELECT data FROM product WHERE guest=? AND id=?",guest,product);
            require(product.equals(facts.getString("id")));
            if (!allowed(facts) || !allowed(current)) return null;
            Q amount = ratio.times(new Q(item.getLong("amount")));
            boolean merged = false;
            for (Need need : needs) {
                if (!product.equals(need.product)) continue;
                Q f = conversion(unit,need.unit,facts);
                if (f == null) continue;
                need.amount = need.amount.add(amount.times(f));
                merged = true;
                break;
            }
            if (!merged) needs.add(new Need(product,unit,facts,amount));
        }
        return needs;
    }

    // Prior eligible dishes consume only virtual balances. Round once per lot per dish.
    private JSONArray allocate(JSONObject meal, boolean target) throws Exception {
        List<Need> needs = requirements(meal);
        if (needs == null) {
            require(!target);
            return null;
        }
        Map<String,Q> draws = new LinkedHashMap<>();
        Map<String,JSONObject> sources = new HashMap<>();
        for (Need need : needs) {
            List<JSONObject> stock = lots.get(need.product);
            if (stock == null) {
                require(!target);
                continue;
            }
            for (JSONObject lot : stock) {
                if (need.amount.n.signum()==0) break;
                String id = lot.getString("id");
                Q f = conversion(lot.getString("unit"),need.unit,need.facts);
                if (f == null) continue;
                Q used = draws.getOrDefault(id,new Q(0));
                Q available = new Q(remaining.get(id)).subtract(used).times(f);
                if (available.n.signum()<=0) continue;
                Q take = available.compareTo(need.amount)<0 ? available : need.amount;
                draws.put(id,used.add(take.divide(f)));
                sources.put(id,lot);
                need.amount = need.amount.subtract(take);
            }
            if (target) require(need.amount.n.signum()==0);
        }
        JSONArray result = new JSONArray();
        for (Map.Entry<String,Q> entry : draws.entrySet()) {
            String id = entry.getKey();
            JSONObject lot = sources.get(id);
            long raw = entry.getValue().ceiling(lot.getString("unit").equals("шт") ? SCALE : 1);
            require(raw<=remaining.get(id));
            remaining.put(id,remaining.get(id)-raw);
            result.put(new JSONObject().put("id",id).put("rev",lot.getLong("rev")).put("amount",raw));
        }
        return result;
    }

    private static String order(JSONObject meal) throws Exception {
        int slot = SLOTS.indexOf(meal.getString("slot"));
        require(slot>=0);
        return slot + meal.getString("id");
    }

    static JSONArray verified(SQLiteDatabase db, String guest, JSONObject stored,
                              JSONArray preview, String today) throws Exception {
        String day = stored.getString("day");
        Cooking cooking = new Cooking(db,guest,day.compareTo(today)>0 ? day : today);
        Map<String,JSONObject> prior = new TreeMap<>();
        String target = order(stored);
        try (Cursor c = db.rawQuery("SELECT data FROM meal WHERE guest=?",new String[]{guest})) {
            while (c.moveToNext()) {
                JSONObject other = new JSONObject(c.getString(0));
                if (other.getString("status").equals("plan") && day.equals(other.getString("day"))
                        && order(other).compareTo(target)<0) prior.put(order(other),other);
            }
        }
        for (JSONObject meal : prior.values()) cooking.allocate(meal,false);
        JSONArray expected = cooking.allocate(stored,true);
        require(expected.length()>0 && preview!=null && preview.length()==expected.length());
        for (int i=0; i<expected.length(); i++) {
            JSONObject a = expected.getJSONObject(i), b = preview.optJSONObject(i);
            require(b!=null && a.getString("id").equals(b.opt("id"))
                    && a.getLong("rev")==integer(b,"rev") && a.getLong("amount")==integer(b,"amount"));
        }
        return expected;
    }
}
