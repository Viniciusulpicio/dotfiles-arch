import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';

const APP_IDS = ['org.gnome.solanum', 'solanum'];
const WIDTH = 280;
const HEIGHT = 320;
const MARGIN = 24;

export default class SolanumOnTop extends Extension {
    enable() {
        this._signals = [];
        this._createdId = global.display.connect('window-created', (_d, win) => this._onWindowCreated(win));
        for (const actor of global.get_window_actors())
            this._apply(actor.meta_window, false);
    }

    disable() {
        if (this._createdId)
            global.display.disconnect(this._createdId);
        this._createdId = null;
        for (const [obj, id] of this._signals) {
            try { obj.disconnect(id); } catch (_e) {}
        }
        this._signals = [];
    }

    _matches(win) {
        const cls = (win.get_wm_class() || '').toLowerCase();
        const gtkId = (win.get_gtk_application_id?.() || '').toLowerCase();
        return APP_IDS.includes(cls) || APP_IDS.includes(gtkId);
    }

    _onWindowCreated(win) {
        const actor = win.get_compositor_private();
        if (!actor) {
            this._apply(win, true);
            return;
        }
        const id = actor.connect('first-frame', () => {
            actor.disconnect(id);
            this._signals = this._signals.filter(([, s]) => s !== id);
            this._apply(win, true);
        });
        this._signals.push([actor, id]);
    }

    _apply(win, place) {
        if (!win || !this._matches(win))
            return;
        if (!win.is_above())
            win.make_above();
        if (!win.is_on_all_workspaces())
            win.stick();
        if (place) {
            const wa = win.get_work_area_for_monitor(win.get_monitor());
            win.move_resize_frame(true,
                wa.x + wa.width - WIDTH - MARGIN,
                wa.y + wa.height - HEIGHT - MARGIN,
                WIDTH, HEIGHT);
        }
    }
}
