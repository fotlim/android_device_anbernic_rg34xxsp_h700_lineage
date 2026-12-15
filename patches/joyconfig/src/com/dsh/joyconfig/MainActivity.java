// sd151: DshJoyConfig - edit the dsh-joymouse mapping file.
// Pure-programmatic UI (no layout resources) so it builds with the plain
// android_app module and no resource pipeline surprises on a 720x480 screen.
package com.dsh.joyconfig;

import android.app.Activity;
import android.os.Bundle;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.widget.AdapterView;
import android.widget.ArrayAdapter;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.SeekBar;
import android.widget.Spinner;
import android.widget.TextView;
import android.widget.Toast;

import java.io.BufferedReader;
import java.io.File;
import java.io.FileOutputStream;
import java.io.FileReader;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

public class MainActivity extends Activity {

    private static final String CONF = "/data/misc/dsh/joymouse.conf";

    // action token -> human label
    private static final String[][] ACTIONS = {
        {"none", "无"},
        {"mleft", "鼠标左键"}, {"mright", "鼠标右键"}, {"mmiddle", "鼠标中键"},
        {"scroll_up", "滚轮上"}, {"scroll_down", "滚轮下"},
        {"enter", "回车/确定"}, {"back", "返回"}, {"home", "主页"},
        {"menu", "菜单"}, {"recents", "最近任务"},
        {"dpad_up", "方向↑"}, {"dpad_down", "方向↓"},
        {"dpad_left", "方向←"}, {"dpad_right", "方向→"},
        {"vol_up", "音量+"}, {"vol_down", "音量-"}, {"mute", "静音"},
        {"play_pause", "播放/暂停"}, {"next", "下一曲"}, {"prev", "上一曲"},
        {"wake", "唤醒鼠标"},
    };

    // slot key -> label
    private static final String[][] SLOTS = {
        {"btn_a", "A"}, {"btn_b", "B"}, {"btn_x", "X"}, {"btn_y", "Y"},
        {"btn_l1", "L1"}, {"btn_r1", "R1"}, {"btn_l2", "L2"}, {"btn_r2", "R2"},
        {"btn_select", "Select"}, {"btn_start", "Start"}, {"btn_menu", "菜单键 F"},
        {"btn_l3", "L3 左摇杆按下"}, {"btn_r3", "R3 右摇杆按下"},
        {"dpad_up", "十字 ↑"}, {"dpad_down", "十字 ↓"},
        {"dpad_left", "十字 ←"}, {"dpad_right", "十字 →"},
    };

    private final Map<String, Spinner> spinners = new LinkedHashMap<>();
    private final Map<String, String> current = new LinkedHashMap<>();
    private SeekBar sbPointer, sbScroll, sbDead, sbHide;
    private TextView lblPointer, lblScroll, lblDead, lblHide;
    private TextView status;

    private int dp(float v) {
        return (int) (v * getResources().getDisplayMetrics().density + 0.5f);
    }

    @Override
    protected void onCreate(Bundle b) {
        super.onCreate(b);

        // Outer: fixed header on top, scrolling middle, fixed action bar at the
        // bottom. The 720x480 panel is too short for 17 mapping rows + sliders,
        // so putting Save/Reload inside the scroll view hid them below the fold
        // (user saw only a black band). Keep the action bar out of the scroller.
        LinearLayout outer = new LinearLayout(this);
        outer.setOrientation(LinearLayout.VERTICAL);
        outer.setBackgroundColor(0xFFFFFFFF);
        outer.setPadding(dp(10), dp(6), dp(10), dp(4));

        TextView title = new TextView(this);
        title.setText("手柄按键映射");
        title.setTextSize(18);
        title.setTextColor(0xFF000000);
        outer.addView(title);

        status = new TextView(this);
        status.setTextSize(11);
        status.setTextColor(0xFF666666);
        outer.addView(status);

        LinearLayout inner = new LinearLayout(this);
        inner.setOrientation(LinearLayout.VERTICAL);

        sbPointer = addSlider(inner, "指针速度", 1, 40, 5, 1);
        sbScroll = addSlider(inner, "滚轮速度", 1, 100, 6, 1);
        sbDead = addSlider(inner, "摇杆死区 %", 0, 90, 22, 1);
        sbHide = addSlider(inner, "空闲隐藏(秒)", 0, 20, 3, 1);

        for (String[] s : SLOTS) {
            inner.addView(makeRow(s[0], s[1]));
        }

        ScrollView sc = new ScrollView(this);
        sc.addView(inner);
        outer.addView(sc, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f));

        // Fixed bottom action bar - always visible.
        LinearLayout btns = new LinearLayout(this);
        btns.setOrientation(LinearLayout.HORIZONTAL);
        btns.setPadding(0, dp(6), 0, 0);

        Button save = new Button(this);
        save.setText("保存并生效");
        save.setOnClickListener(v -> save());
        btns.addView(save, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1));

        Button reload = new Button(this);
        reload.setText("重新载入");
        reload.setOnClickListener(v -> { load(); Toast.makeText(this, "已读取当前配置", Toast.LENGTH_SHORT).show(); });
        btns.addView(reload, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1));

        outer.addView(btns);

        setContentView(outer);

        load();
    }

    private SeekBar addSlider(LinearLayout parent, String name, int min, int max, int def, int step) {
        final TextView label = new TextView(this);
        label.setTextSize(13);
        LinearLayout row = new LinearLayout(this);
        row.setOrientation(LinearLayout.HORIZONTAL);
        row.setGravity(Gravity.CENTER_VERTICAL);
        row.setPadding(0, dp(4), 0, 0);

        TextView nameView = new TextView(this);
        nameView.setText(name);
        nameView.setTextSize(13);
        nameView.setWidth(dp(120));
        row.addView(nameView);

        SeekBar sb = new SeekBar(this);
        sb.setMax((max - min) / step);
        row.addView(sb, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1));
        row.addView(label);
        parent.addView(row);

        if (name.startsWith("指针")) sbPointer = sb;
        else if (name.startsWith("滚轮")) sbScroll = sb;
        else if (name.startsWith("摇杆")) sbDead = sb;
        else sbHide = sb;

        label.setText(String.valueOf(def));
        sb.setOnSeekBarChangeListener(new SeekBar.OnSeekBarChangeListener() {
            public void onProgressChanged(SeekBar s, int p, boolean fromUser) {
                label.setText(String.valueOf(min + p * step));
            }
            public void onStartTrackingTouch(SeekBar s) {}
            public void onStopTrackingTouch(SeekBar s) {}
        });
        return sb;
    }

    private View makeRow(final String key, String label) {
        LinearLayout row = new LinearLayout(this);
        row.setOrientation(LinearLayout.HORIZONTAL);
        row.setGravity(Gravity.CENTER_VERTICAL);
        row.setPadding(0, dp(3), 0, 0);

        TextView name = new TextView(this);
        name.setText(label);
        name.setTextSize(13);
        name.setWidth(dp(120));
        row.addView(name);

        Spinner sp = new Spinner(this);
        List<String> labels = new ArrayList<>();
        for (String[] a : ACTIONS) labels.add(a[1]);
        ArrayAdapter<String> ad = new ArrayAdapter<>(this, android.R.layout.simple_spinner_item, labels);
        ad.setDropDownViewResource(android.R.layout.simple_spinner_dropdown_item);
        sp.setAdapter(ad);
        row.addView(sp, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1));

        spinners.put(key, sp);
        return row;
    }

    private static int actionIndex(String token) {
        for (int i = 0; i < ACTIONS.length; i++)
            if (ACTIONS[i][0].equals(token)) return i;
        return 0;
    }

    private static String actionToken(int index) {
        if (index < 0 || index >= ACTIONS.length) return "none";
        return ACTIONS[index][0];
    }

    private void load() {
        current.clear();
        int pspd = 5, scroll = 6, dead = 22, hides = 3;
        File f = new File(CONF);
        if (f.exists()) {
            try (BufferedReader r = new BufferedReader(new FileReader(f))) {
                String line;
                while ((line = r.readLine()) != null) {
                    line = line.trim();
                    if (line.isEmpty() || line.startsWith("#")) continue;
                    int eq = line.indexOf('=');
                    if (eq < 0) continue;
                    String k = line.substring(0, eq).trim();
                    String v = line.substring(eq + 1).trim();
                    if (k.equals("pointer_speed")) pspd = parseInt(v, 5);
                    else if (k.equals("scroll_speed")) scroll = parseInt(v, 6);
                    else if (k.equals("deadzone")) dead = parseInt(v, 22);
                    else if (k.equals("hide_ms")) hides = parseInt(v, 3000) / 1000;
                    else if (spinners.containsKey(k)) current.put(k, v);
                }
            } catch (Exception e) {
                status.setText("读取失败: " + e.getMessage());
            }
        }
        sbPointer.setProgress(clamp(pspd, 1, 40) - 1);
        sbScroll.setProgress(clamp(scroll, 1, 100) - 1);
        sbDead.setProgress(clamp(dead, 0, 90));
        sbHide.setProgress(clamp(hides, 0, 20));
        // reflect slider labels
        updateSliderText();

        for (String[] s : SLOTS) {
            String tok = current.containsKey(s[0]) ? current.get(s[0]) : "none";
            Spinner sp = spinners.get(s[0]);
            if (sp != null) sp.setSelection(actionIndex(tok), false);
        }
        status.setText(f.exists() ? ("配置: " + CONF) : "尚无配置，保存后生成默认值");
    }

    private void updateSliderText() {
        // labels are updated by listeners on user change; force one refresh:
        sbPointer.setProgress(sbPointer.getProgress());
        sbScroll.setProgress(sbScroll.getProgress());
        sbDead.setProgress(sbDead.getProgress());
        sbHide.setProgress(sbHide.getProgress());
    }

    private void save() {
        int pspd = sbPointer.getProgress() + 1;
        int scroll = sbScroll.getProgress() + 1;
        int dead = sbDead.getProgress();
        int hides = sbHide.getProgress();

        StringBuilder sb = new StringBuilder();
        sb.append("# dsh-joymouse config. Edited by DshJoyConfig app.\n");
        sb.append("pointer_speed=").append(pspd).append('\n');
        sb.append("scroll_speed=").append(scroll).append('\n');
        sb.append("deadzone=").append(dead).append('\n');
        sb.append("hide_ms=").append(hides * 1000).append('\n');
        for (String[] s : SLOTS) {
            Spinner sp = spinners.get(s[0]);
            String tok = actionToken(sp == null ? 0 : sp.getSelectedItemPosition());
            sb.append(s[0]).append('=').append(tok).append('\n');
        }

        File f = new File(CONF);
        try {
            File dir = f.getParentFile();
            if (dir != null && !dir.exists()) dir.mkdirs();
            try (FileOutputStream out = new FileOutputStream(f)) {
                out.write(sb.toString().getBytes("UTF-8"));
            }
            // best effort: let the world write it so any uid can re-edit
            try { f.setReadable(true, false); f.setWritable(true, false); } catch (Exception ignore) {}
            status.setText("已保存，" + "约 1 秒内生效");
            Toast.makeText(this, "已保存，1 秒内生效", Toast.LENGTH_SHORT).show();
        } catch (Exception e) {
            status.setText("保存失败: " + e.getMessage());
            Toast.makeText(this, "保存失败: " + e.getMessage(), Toast.LENGTH_LONG).show();
        }
    }

    private static int parseInt(String s, int def) {
        try { return Integer.parseInt(s.trim()); } catch (Exception e) { return def; }
    }

    private static int clamp(int v, int lo, int hi) { return v < lo ? lo : (v > hi ? hi : v); }
}
