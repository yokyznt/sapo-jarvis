using System.Collections.Generic;
using Godot;

namespace Sapo;

static class MenuArt
{
    static readonly Dictionary<string, (string tint, string svg)> Art = new()
    {
        ["talk"] = ("#8fe06a", "<path d='M36 24h16a7 7 0 0 1 7 7v10a7 7 0 0 1-7 7h-1l1 8-9-8h-7a7 7 0 0 1-7-7V31a7 7 0 0 1 7-7z' fill='#4fae35' stroke='#2b2a33' stroke-width='3' stroke-linejoin='round' stroke-linecap='round'/><path d='M12 9h27a8 8 0 0 1 8 8v13a8 8 0 0 1-8 8H23l-11 9 2-9h-2a8 8 0 0 1-8-8V17a8 8 0 0 1 8-8z' fill='#fffdf4' stroke='#2b2a33' stroke-width='3' stroke-linejoin='round' stroke-linecap='round'/><circle cx='15.5' cy='23.5' r='3.2' fill='#4fae35'/><circle cx='25.5' cy='23.5' r='3.2' fill='#4fae35'/><circle cx='35.5' cy='23.5' r='3.2' fill='#4fae35'/>"),
        ["cursor"] = ("#ffe08a", "<path d='M17 9 L17 49 L27.5 40 L34.5 56 L43.5 52 L36.5 36.5 L50 35 Z' fill='#f2b632' stroke='#2b2a33' stroke-width='3' stroke-linejoin='round' stroke-linecap='round'/><path d='M22 19 L22 36' stroke='#fff3c4' stroke-width='3' stroke-linecap='round'/>"),
        ["feed"] = ("#ffc0ab", "<path d='M32 17c9-5 23-1 22 11-1 13-13 27-22 30C23 55 11 41 10 28 9 16 23 12 32 17z' fill='#ef4a4f' stroke='#2b2a33' stroke-width='3' stroke-linejoin='round' stroke-linecap='round'/><path d='M16 27c0-4 2-6 5-7' fill='none' stroke='#ffb3ab' stroke-width='3.5' stroke-linecap='round'/><path d='M32 20c-5 5-10 4-14 1 3-1 5-3 6-6-3-1-5-3-6-6 5 0 9 1 12 4 0-4 1-7 5-9 1 3 1 6 0 9 4-2 8-3 12-2-2 3-4 5-7 6 2 2 4 3 7 4-5 3-10 3-15-1z' fill='#5fc03f' stroke='#2b2a33' stroke-width='3' stroke-linejoin='round' stroke-linecap='round'/><g fill='#ffe08a'><ellipse cx='23' cy='32' rx='1.7' ry='2.4'/><ellipse cx='33' cy='30' rx='1.7' ry='2.4'/><ellipse cx='43' cy='32' rx='1.7' ry='2.4'/><ellipse cx='28' cy='41' rx='1.7' ry='2.4'/><ellipse cx='38' cy='41' rx='1.7' ry='2.4'/><ellipse cx='33' cy='50' rx='1.7' ry='2.4'/></g>"),
        ["prefs"] = ("#b9d4ff", "<path d='M51.3 26.8 L58.7 27.8 L58.7 36.2 L51.3 37.2 L49.3 42.0 L53.8 47.9 L47.9 53.8 L42.0 49.3 L37.2 51.3 L36.2 58.7 L27.8 58.7 L26.8 51.3 L22.0 49.3 L16.1 53.8 L10.2 47.9 L14.7 42.0 L12.7 37.2 L5.3 36.2 L5.3 27.8 L12.7 26.8 L14.7 22.0 L10.2 16.1 L16.1 10.2 L22.0 14.7 L26.8 12.7 L27.8 5.3 L36.2 5.3 L37.2 12.7 L42.0 14.7 L47.9 10.2 L53.8 16.1 L49.3 22.0Z' fill='#ffc84a' stroke='#2b2a33' stroke-width='3' stroke-linejoin='round' stroke-linecap='round'/><circle cx='32' cy='32' r='12' fill='#fffdf4' stroke='#2b2a33' stroke-width='3' stroke-linejoin='round' stroke-linecap='round'/><rect x='25.5' y='26.5' width='4.6' height='9' rx='2.300' fill='#2b2a33'/><rect x='33.900' y='26.5' width='4.6' height='9' rx='2.300' fill='#2b2a33'/>"),
        ["quit"] = ("#d9ccff", "<rect x='10' y='7' width='30' height='50' rx='5' fill='#5a4a86' stroke='#2b2a33' stroke-width='3' stroke-linejoin='round' stroke-linecap='round'/><path d='M12 9l19 7v45L12 56z' fill='#a07be0' stroke='#2b2a33' stroke-width='3' stroke-linejoin='round' stroke-linecap='round'/><circle cx='26' cy='38' r='2.6' fill='#ffe08a'/><path d='M41 26h7v-8l12 14-12 14v-8h-7z' fill='#ff6a5e' stroke='#2b2a33' stroke-width='3' stroke-linejoin='round' stroke-linecap='round'/>"),
    };
    static readonly Dictionary<(string, int), Texture2D> Cache = new();

    public static (Color tint, Texture2D art) Get(string id, int px)
    {
        if (!Art.TryGetValue(id, out var a)) return (Colors.White, null);
        if (!Cache.TryGetValue((id, px), out var t))
        {
            var img = new Image();
            t = img.LoadSvgFromString("<svg xmlns='http://www.w3.org/2000/svg' width='64' height='64' viewBox='0 0 64 64'>" + a.svg + "</svg>", px / 64f) == Error.Ok ? ImageTexture.CreateFromImage(img) : null;
            Cache[(id, px)] = t;
        }
        return (Color.FromHtml(a.tint), t);
    }
}
