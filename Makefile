PREFIX ?= /usr/local
DESTDIR ?=
APPDIR = $(DESTDIR)$(PREFIX)/share/fuwamoco-tracker

.PHONY: install uninstall serve

install:
	install -d $(APPDIR)
	cp -r app/. $(APPDIR)/
	find $(APPDIR) -type d -exec chmod 755 {} +
	find $(APPDIR) -type f -exec chmod 644 {} +
	sed 's#/usr/share/fuwamoco-tracker#$(PREFIX)/share/fuwamoco-tracker#' packaging/fuwamoco-tracker > fuwamoco-tracker.tmp
	install -Dm755 fuwamoco-tracker.tmp $(DESTDIR)$(PREFIX)/bin/fuwamoco-tracker
	rm -f fuwamoco-tracker.tmp
	install -Dm644 packaging/fuwamoco-tracker.desktop $(DESTDIR)$(PREFIX)/share/applications/fuwamoco-tracker.desktop
	install -Dm644 packaging/fuwamoco-tracker.png $(DESTDIR)$(PREFIX)/share/icons/hicolor/512x512/apps/fuwamoco-tracker.png
	install -Dm644 LICENSE $(DESTDIR)$(PREFIX)/share/licenses/fuwamoco-tracker/LICENSE

uninstall:
	rm -rf $(DESTDIR)$(PREFIX)/share/fuwamoco-tracker
	rm -f $(DESTDIR)$(PREFIX)/bin/fuwamoco-tracker
	rm -f $(DESTDIR)$(PREFIX)/share/applications/fuwamoco-tracker.desktop
	rm -f $(DESTDIR)$(PREFIX)/share/icons/hicolor/512x512/apps/fuwamoco-tracker.png

# quick dev server without installing
serve:
	python3 -m http.server 8000 --bind 127.0.0.1 --directory app
