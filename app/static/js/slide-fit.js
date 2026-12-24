/**
 * Fits slideshow photos to the screen without distorting them.
 * ES5 only (iPad 2 / iOS 9.3.5, which has no object-position).
 */
(function () {
    'use strict';

    // Crop anyway when this much of the photo stays visible: thin borders look worse.
    var NEGLIGIBLE_CROP_VISIBLE = 0.9;

    function read(img, name, fallback) {
        var value = parseFloat(img.getAttribute('data-' + name));
        return isNaN(value) ? fallback : value;
    }

    // Position along one axis: centre the photo, or aim at `centre` without leaving a gap.
    function offset(size, box, centre) {
        if (size <= box) {
            return (box - size) / 2;
        }
        return Math.min(0, Math.max(box - size, box / 2 - centre * size));
    }

    function fit(img) {
        var boxWidth = img.parentNode.clientWidth;
        var boxHeight = img.parentNode.clientHeight;
        var width = img.naturalWidth;
        var height = img.naturalHeight;
        if (!boxWidth || !boxHeight || !width || !height) {
            return;
        }

        var mode = img.getAttribute('data-display-mode');
        var relative = (width / height) / (boxWidth / boxHeight);
        var visible = Math.min(relative, 1 / relative);
        var cropsSides = relative > 1;
        var start = read(img, cropsSides ? 'keep-left' : 'keep-top', 0);
        var end = read(img, cropsSides ? 'keep-right' : 'keep-bottom', 1);
        var keepFits = end - start <= visible;
        var crop = mode === 'crop' ||
            (mode !== 'borders' && (keepFits || visible >= NEGLIGIBLE_CROP_VISIBLE));
        var scale = crop
            ? Math.max(boxWidth / width, boxHeight / height)
            : Math.min(boxWidth / width, boxHeight / height);

        var centreX = read(img, 'focus-x', 0.5);
        var centreY = read(img, 'focus-y', 0.5);
        if (keepFits && cropsSides) {
            centreX = (start + end) / 2;
        } else if (keepFits) {
            centreY = (start + end) / 2;
        }

        img.style.width = (width * scale) + 'px';
        img.style.height = (height * scale) + 'px';
        img.style.left = offset(width * scale, boxWidth, centreX) + 'px';
        img.style.top = offset(height * scale, boxHeight, centreY) + 'px';
    }

    function fitAll() {
        var images = document.querySelectorAll('img.full-slide');
        for (var i = 0; i < images.length; i++) {
            fit(images[i]);
        }
    }

    // Image load events do not bubble: capture them, so swapped-in slides are handled.
    document.addEventListener('load', function (event) {
        if (event.target.className === 'full-slide') {
            fit(event.target);
        }
    }, true);
    window.addEventListener('resize', fitAll);
    window.addEventListener('orientationchange', fitAll);
}());
