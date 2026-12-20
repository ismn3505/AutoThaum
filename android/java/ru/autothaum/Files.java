package ru.autothaum;

import android.content.ContentProvider;
import android.content.ContentValues;
import android.database.Cursor;
import android.database.MatrixCursor;
import android.net.Uri;
import android.os.ParcelFileDescriptor;
import android.provider.OpenableColumns;
import java.io.File;
import java.io.FileNotFoundException;

/** Отдаёт другим приложениям ровно два файла: снимок камеры и схему для «Поделиться». */
public class Files extends ContentProvider {
    static final String PHOTO = "photo.jpg", SHARE = "schema.png";

    static Uri uri(String name) { return Uri.parse("content://ru.autothaum.files/" + name); }

    private File file(Uri u) throws FileNotFoundException {
        String n = u.getLastPathSegment();
        if (!PHOTO.equals(n) && !SHARE.equals(n)) throw new FileNotFoundException();
        return new File(getContext().getCacheDir(), n);
    }

    @Override public boolean onCreate() { return true; }

    @Override public ParcelFileDescriptor openFile(Uri u, String mode) throws FileNotFoundException {
        return ParcelFileDescriptor.open(file(u), ParcelFileDescriptor.parseMode(mode));
    }

    @Override public String getType(Uri u) { return PHOTO.equals(u.getLastPathSegment()) ? "image/jpeg" : "image/png"; }

    @Override public Cursor query(Uri u, String[] p, String s, String[] a, String o) {
        MatrixCursor c = new MatrixCursor(new String[]{OpenableColumns.DISPLAY_NAME, OpenableColumns.SIZE});
        try {
            c.addRow(new Object[]{u.getLastPathSegment(), file(u).length()});
        } catch (FileNotFoundException e) { /* чужое имя: пустой ответ */ }
        return c;
    }

    @Override public Uri insert(Uri u, ContentValues v) { return null; }
    @Override public int delete(Uri u, String s, String[] a) { return 0; }
    @Override public int update(Uri u, ContentValues v, String s, String[] a) { return 0; }
}
