// 官方情绪（Pollen Robotics microduck_emotions，Apache-2.0）。tools/import_emotions.py 生成，不要手改。
// 不放进「全部动作」：首页单独一段（#emotions），详情页按 id 照样能打开。
(function (P) {
  P.sources.official = '官方情绪';
  P.emotions = [
    {
      "id": "emotion-sad",
      "emotionId": "sad",
      "name": "难过",
      "source": "official",
      "type": "emotion",
      "desc": "垂下头，轻轻摇头，发出低低的咕咕声。",
      "meta": "7.5 s",
      "bg": "#FFD3A6",
      "pills": [
        "关键帧 + 叫声",
        "7.5 s",
        "要配套驱动 control.68"
      ],
      "status": {
        "text": "下一版软件（2026.12.9）起能用",
        "kind": "dashed"
      },
      "media": {
        "label": "Pollen 官方演示",
        "audio": true,
        "original": "https://raw.githubusercontent.com/pollen-robotics/microduck_emotions/431c73df8a9d3cb6b6067d09ced6c169fdfa59fd/previews/sad.mp4",
        "caption": "Pollen Robotics 官方仿真演示（有声音）。不是飞特鸭子的实拍，实际效果以鸭子上为准。"
      },
      "checksTitle": "在复刻版上怎么用",
      "checks": [
        {
          "s": "todo",
          "t": "下一版软件更新（2026.12.9）起能用，还没发布。现在的软件里还没有。"
        },
        {
          "s": "ok",
          "t": "Pollen Robotics 官方出的情绪：一段头、身体、嘴的关键帧（每 0.1 秒一格），配一段叫声。不是单独的模型，平衡还是走路模型在管。"
        },
        {
          "s": "half",
          "t": "官方特意把低头幅度减了一半：低得太多，头的重量往前，真鸭子会往前迈一步。"
        },
        {
          "s": "half",
          "t": "到时候要在「设置 → 软件更新 → 配套驱动更新」装 control.68：13 个情绪的文件会跟着装到卡上 /var/lib/robot/emotions/，主程序开机时读。不用下载、也不用在 Studio「动作」页导入，那里只收动作模型。"
        },
        {
          "s": "half",
          "t": "装好以后的用法：先按 Start 站好、开始走，在 Studio「动作」页「我的动作」的「情绪」里点「做」，也能绑到手柄键上。做的时候摇杆暂停，叫声从鸭子的喇叭出，一次做一个。"
        },
        {
          "s": "half",
          "t": "上面的视频是 Pollen 在自己的仿真里做的演示，不是飞特鸭子的实拍。飞特舵机上做出来的幅度和快慢会有差别；页面上的秒数按鸭子上那份关键帧算，跟视频不完全一样。"
        }
      ],
      "filesTitle": "官方原始文件",
      "files": [
        {
          "name": "keyframes/sad.json",
          "what": "官方关键帧：头、身体、嘴，每 0.1 秒一格",
          "size": "13 KB",
          "href": "https://raw.githubusercontent.com/pollen-robotics/microduck_emotions/431c73df8a9d3cb6b6067d09ced6c169fdfa59fd/keyframes/sad.json"
        },
        {
          "name": "sounds/sad.wav",
          "what": "官方叫声",
          "size": "285 KB",
          "href": "https://raw.githubusercontent.com/pollen-robotics/microduck_emotions/431c73df8a9d3cb6b6067d09ced6c169fdfa59fd/sounds/sad.wav"
        },
        {
          "name": "LICENSE",
          "what": "Apache-2.0 许可全文",
          "size": "11 KB",
          "href": "https://raw.githubusercontent.com/pollen-robotics/microduck_emotions/431c73df8a9d3cb6b6067d09ced6c169fdfa59fd/LICENSE"
        }
      ],
      "download": {
        "href": "https://github.com/pollen-robotics/microduck_emotions/archive/431c73df8a9d3cb6b6067d09ced6c169fdfa59fd.zip",
        "label": "下载官方原始文件 ↗",
        "external": true
      },
      "credit": {
        "author": "Pollen Robotics",
        "license": "Apache-2.0",
        "url": "https://github.com/pollen-robotics/microduck_emotions/tree/431c73df8a9d3cb6b6067d09ced6c169fdfa59fd",
        "text": "pollen-robotics/microduck_emotions · 提交 431c73d"
      },
      "retrainTitle": "想做一个自己的情绪？",
      "retrain": "格式很简单：每 0.1 秒一格，写头、身体、嘴相对站姿偏了多少，再配一段 WAV。不用训练模型，平衡交给走路模型。官方仓库里有格式说明，还有合成鸭子叫声的脚本。自己做的情绪，Studio 里现在还没有装到鸭子上的入口。",
      "retrainLink": {
        "href": "https://github.com/pollen-robotics/microduck_emotions/tree/431c73df8a9d3cb6b6067d09ced6c169fdfa59fd",
        "label": "看官方的格式说明"
      }
    },
    {
      "id": "emotion-devastated",
      "emotionId": "devastated",
      "name": "委屈",
      "source": "official",
      "type": "emotion",
      "desc": "坐下来，垂头抽泣，做完保持坐着（用「坐下 / 站起」站回来）。",
      "meta": "8.5 s",
      "bg": "#FFC21F",
      "pills": [
        "关键帧 + 叫声",
        "8.5 s",
        "要配套驱动 control.68"
      ],
      "status": {
        "text": "下一版软件（2026.12.9）起能用",
        "kind": "dashed"
      },
      "media": {
        "label": "Pollen 官方演示",
        "audio": true,
        "original": "https://raw.githubusercontent.com/pollen-robotics/microduck_emotions/431c73df8a9d3cb6b6067d09ced6c169fdfa59fd/previews/devastated.mp4",
        "caption": "Pollen Robotics 官方仿真演示（有声音）。不是飞特鸭子的实拍，实际效果以鸭子上为准。"
      },
      "checksTitle": "在复刻版上怎么用",
      "checks": [
        {
          "s": "todo",
          "t": "下一版软件更新（2026.12.9）起能用，还没发布。现在的软件里还没有。"
        },
        {
          "s": "ok",
          "t": "Pollen Robotics 官方出的情绪：一段头、身体、嘴的关键帧（每 0.1 秒一格），配一段叫声。不是单独的模型，平衡还是走路模型在管。"
        },
        {
          "s": "half",
          "t": "做到一半会坐下，做完保持坐着，要用「坐下 / 站起」站回来。官方视频开头多 0.3 秒，鸭子上没有这一段。"
        },
        {
          "s": "half",
          "t": "到时候要在「设置 → 软件更新 → 配套驱动更新」装 control.68：13 个情绪的文件会跟着装到卡上 /var/lib/robot/emotions/，主程序开机时读。不用下载、也不用在 Studio「动作」页导入，那里只收动作模型。"
        },
        {
          "s": "half",
          "t": "装好以后的用法：先按 Start 站好、开始走，在 Studio「动作」页「我的动作」的「情绪」里点「做」，也能绑到手柄键上。做的时候摇杆暂停，叫声从鸭子的喇叭出，一次做一个。"
        },
        {
          "s": "half",
          "t": "上面的视频是 Pollen 在自己的仿真里做的演示，不是飞特鸭子的实拍。飞特舵机上做出来的幅度和快慢会有差别；页面上的秒数按鸭子上那份关键帧算，跟视频不完全一样。"
        }
      ],
      "filesTitle": "官方原始文件",
      "files": [
        {
          "name": "keyframes/devastated.json",
          "what": "官方关键帧：头、身体、嘴，每 0.1 秒一格",
          "size": "17 KB",
          "href": "https://raw.githubusercontent.com/pollen-robotics/microduck_emotions/431c73df8a9d3cb6b6067d09ced6c169fdfa59fd/keyframes/devastated.json"
        },
        {
          "name": "sounds/devastated.wav",
          "what": "官方叫声",
          "size": "619 KB",
          "href": "https://raw.githubusercontent.com/pollen-robotics/microduck_emotions/431c73df8a9d3cb6b6067d09ced6c169fdfa59fd/sounds/devastated.wav"
        },
        {
          "name": "LICENSE",
          "what": "Apache-2.0 许可全文",
          "size": "11 KB",
          "href": "https://raw.githubusercontent.com/pollen-robotics/microduck_emotions/431c73df8a9d3cb6b6067d09ced6c169fdfa59fd/LICENSE"
        }
      ],
      "download": {
        "href": "https://github.com/pollen-robotics/microduck_emotions/archive/431c73df8a9d3cb6b6067d09ced6c169fdfa59fd.zip",
        "label": "下载官方原始文件 ↗",
        "external": true
      },
      "credit": {
        "author": "Pollen Robotics",
        "license": "Apache-2.0",
        "url": "https://github.com/pollen-robotics/microduck_emotions/tree/431c73df8a9d3cb6b6067d09ced6c169fdfa59fd",
        "text": "pollen-robotics/microduck_emotions · 提交 431c73d"
      },
      "retrainTitle": "想做一个自己的情绪？",
      "retrain": "格式很简单：每 0.1 秒一格，写头、身体、嘴相对站姿偏了多少，再配一段 WAV。不用训练模型，平衡交给走路模型。官方仓库里有格式说明，还有合成鸭子叫声的脚本。自己做的情绪，Studio 里现在还没有装到鸭子上的入口。",
      "retrainLink": {
        "href": "https://github.com/pollen-robotics/microduck_emotions/tree/431c73df8a9d3cb6b6067d09ced6c169fdfa59fd",
        "label": "看官方的格式说明"
      }
    },
    {
      "id": "emotion-curious",
      "emotionId": "curious",
      "name": "好奇",
      "source": "official",
      "type": "emotion",
      "desc": "左右歪头，像在问「这是什么？」。",
      "meta": "2.9 s",
      "bg": "#ECE9E1",
      "pills": [
        "关键帧 + 叫声",
        "2.9 s",
        "要配套驱动 control.68"
      ],
      "status": {
        "text": "下一版软件（2026.12.9）起能用",
        "kind": "dashed"
      },
      "media": {
        "label": "Pollen 官方演示",
        "audio": true,
        "original": "https://raw.githubusercontent.com/pollen-robotics/microduck_emotions/431c73df8a9d3cb6b6067d09ced6c169fdfa59fd/previews/curious.mp4",
        "caption": "Pollen Robotics 官方仿真演示（有声音）。不是飞特鸭子的实拍，实际效果以鸭子上为准。"
      },
      "checksTitle": "在复刻版上怎么用",
      "checks": [
        {
          "s": "todo",
          "t": "下一版软件更新（2026.12.9）起能用，还没发布。现在的软件里还没有。"
        },
        {
          "s": "ok",
          "t": "Pollen Robotics 官方出的情绪：一段头、身体、嘴的关键帧（每 0.1 秒一格），配一段叫声。不是单独的模型，平衡还是走路模型在管。"
        },
        {
          "s": "half",
          "t": "鸭子上只做左右歪头。视频里头还会先往前伸，那一段会让真鸭子往前迈步，官方给真机的版本去掉了。"
        },
        {
          "s": "half",
          "t": "到时候要在「设置 → 软件更新 → 配套驱动更新」装 control.68：13 个情绪的文件会跟着装到卡上 /var/lib/robot/emotions/，主程序开机时读。不用下载、也不用在 Studio「动作」页导入，那里只收动作模型。"
        },
        {
          "s": "half",
          "t": "装好以后的用法：先按 Start 站好、开始走，在 Studio「动作」页「我的动作」的「情绪」里点「做」，也能绑到手柄键上。做的时候摇杆暂停，叫声从鸭子的喇叭出，一次做一个。"
        },
        {
          "s": "half",
          "t": "上面的视频是 Pollen 在自己的仿真里做的演示，不是飞特鸭子的实拍。飞特舵机上做出来的幅度和快慢会有差别；页面上的秒数按鸭子上那份关键帧算，跟视频不完全一样。"
        }
      ],
      "filesTitle": "官方原始文件",
      "files": [
        {
          "name": "keyframes/curious.json",
          "what": "官方关键帧：头、身体、嘴，每 0.1 秒一格",
          "size": "5 KB",
          "href": "https://raw.githubusercontent.com/pollen-robotics/microduck_emotions/431c73df8a9d3cb6b6067d09ced6c169fdfa59fd/keyframes/curious.json"
        },
        {
          "name": "sounds/curious.wav",
          "what": "官方叫声",
          "size": "134 KB",
          "href": "https://raw.githubusercontent.com/pollen-robotics/microduck_emotions/431c73df8a9d3cb6b6067d09ced6c169fdfa59fd/sounds/curious.wav"
        },
        {
          "name": "LICENSE",
          "what": "Apache-2.0 许可全文",
          "size": "11 KB",
          "href": "https://raw.githubusercontent.com/pollen-robotics/microduck_emotions/431c73df8a9d3cb6b6067d09ced6c169fdfa59fd/LICENSE"
        }
      ],
      "download": {
        "href": "https://github.com/pollen-robotics/microduck_emotions/archive/431c73df8a9d3cb6b6067d09ced6c169fdfa59fd.zip",
        "label": "下载官方原始文件 ↗",
        "external": true
      },
      "credit": {
        "author": "Pollen Robotics",
        "license": "Apache-2.0",
        "url": "https://github.com/pollen-robotics/microduck_emotions/tree/431c73df8a9d3cb6b6067d09ced6c169fdfa59fd",
        "text": "pollen-robotics/microduck_emotions · 提交 431c73d"
      },
      "retrainTitle": "想做一个自己的情绪？",
      "retrain": "格式很简单：每 0.1 秒一格，写头、身体、嘴相对站姿偏了多少，再配一段 WAV。不用训练模型，平衡交给走路模型。官方仓库里有格式说明，还有合成鸭子叫声的脚本。自己做的情绪，Studio 里现在还没有装到鸭子上的入口。",
      "retrainLink": {
        "href": "https://github.com/pollen-robotics/microduck_emotions/tree/431c73df8a9d3cb6b6067d09ced6c169fdfa59fd",
        "label": "看官方的格式说明"
      }
    },
    {
      "id": "emotion-mmh",
      "emotionId": "mmh",
      "name": "疑惑",
      "source": "official",
      "type": "emotion",
      "desc": "小幅歪头，发出一声疑问。",
      "meta": "1.9 s",
      "bg": "#FFD3A6",
      "pills": [
        "关键帧 + 叫声",
        "1.9 s",
        "要配套驱动 control.68"
      ],
      "status": {
        "text": "下一版软件（2026.12.9）起能用",
        "kind": "dashed"
      },
      "media": {
        "label": "Pollen 官方演示",
        "audio": true,
        "original": "https://raw.githubusercontent.com/pollen-robotics/microduck_emotions/431c73df8a9d3cb6b6067d09ced6c169fdfa59fd/previews/mmh.mp4",
        "caption": "Pollen Robotics 官方仿真演示（有声音）。不是飞特鸭子的实拍，实际效果以鸭子上为准。"
      },
      "checksTitle": "在复刻版上怎么用",
      "checks": [
        {
          "s": "todo",
          "t": "下一版软件更新（2026.12.9）起能用，还没发布。现在的软件里还没有。"
        },
        {
          "s": "ok",
          "t": "Pollen Robotics 官方出的情绪：一段头、身体、嘴的关键帧（每 0.1 秒一格），配一段叫声。不是单独的模型，平衡还是走路模型在管。"
        },
        {
          "s": "half",
          "t": "到时候要在「设置 → 软件更新 → 配套驱动更新」装 control.68：13 个情绪的文件会跟着装到卡上 /var/lib/robot/emotions/，主程序开机时读。不用下载、也不用在 Studio「动作」页导入，那里只收动作模型。"
        },
        {
          "s": "half",
          "t": "装好以后的用法：先按 Start 站好、开始走，在 Studio「动作」页「我的动作」的「情绪」里点「做」，也能绑到手柄键上。做的时候摇杆暂停，叫声从鸭子的喇叭出，一次做一个。"
        },
        {
          "s": "half",
          "t": "上面的视频是 Pollen 在自己的仿真里做的演示，不是飞特鸭子的实拍。飞特舵机上做出来的幅度和快慢会有差别；页面上的秒数按鸭子上那份关键帧算，跟视频不完全一样。"
        }
      ],
      "filesTitle": "官方原始文件",
      "files": [
        {
          "name": "keyframes/mmh.json",
          "what": "官方关键帧：头、身体、嘴，每 0.1 秒一格",
          "size": "5 KB",
          "href": "https://raw.githubusercontent.com/pollen-robotics/microduck_emotions/431c73df8a9d3cb6b6067d09ced6c169fdfa59fd/keyframes/mmh.json"
        },
        {
          "name": "sounds/mmh.wav",
          "what": "官方叫声",
          "size": "94 KB",
          "href": "https://raw.githubusercontent.com/pollen-robotics/microduck_emotions/431c73df8a9d3cb6b6067d09ced6c169fdfa59fd/sounds/mmh.wav"
        },
        {
          "name": "LICENSE",
          "what": "Apache-2.0 许可全文",
          "size": "11 KB",
          "href": "https://raw.githubusercontent.com/pollen-robotics/microduck_emotions/431c73df8a9d3cb6b6067d09ced6c169fdfa59fd/LICENSE"
        }
      ],
      "download": {
        "href": "https://github.com/pollen-robotics/microduck_emotions/archive/431c73df8a9d3cb6b6067d09ced6c169fdfa59fd.zip",
        "label": "下载官方原始文件 ↗",
        "external": true
      },
      "credit": {
        "author": "Pollen Robotics",
        "license": "Apache-2.0",
        "url": "https://github.com/pollen-robotics/microduck_emotions/tree/431c73df8a9d3cb6b6067d09ced6c169fdfa59fd",
        "text": "pollen-robotics/microduck_emotions · 提交 431c73d"
      },
      "retrainTitle": "想做一个自己的情绪？",
      "retrain": "格式很简单：每 0.1 秒一格，写头、身体、嘴相对站姿偏了多少，再配一段 WAV。不用训练模型，平衡交给走路模型。官方仓库里有格式说明，还有合成鸭子叫声的脚本。自己做的情绪，Studio 里现在还没有装到鸭子上的入口。",
      "retrainLink": {
        "href": "https://github.com/pollen-robotics/microduck_emotions/tree/431c73df8a9d3cb6b6067d09ced6c169fdfa59fd",
        "label": "看官方的格式说明"
      }
    },
    {
      "id": "emotion-yes",
      "emotionId": "yes",
      "name": "点头",
      "source": "official",
      "type": "emotion",
      "desc": "点一下头，嘎一声表示同意。",
      "meta": "1.4 s",
      "bg": "#FFC21F",
      "pills": [
        "关键帧 + 叫声",
        "1.4 s",
        "要配套驱动 control.68"
      ],
      "status": {
        "text": "下一版软件（2026.12.9）起能用",
        "kind": "dashed"
      },
      "media": {
        "label": "Pollen 官方演示",
        "audio": true,
        "original": "https://raw.githubusercontent.com/pollen-robotics/microduck_emotions/431c73df8a9d3cb6b6067d09ced6c169fdfa59fd/previews/yes.mp4",
        "caption": "Pollen Robotics 官方仿真演示（有声音）。不是飞特鸭子的实拍，实际效果以鸭子上为准。"
      },
      "checksTitle": "在复刻版上怎么用",
      "checks": [
        {
          "s": "todo",
          "t": "下一版软件更新（2026.12.9）起能用，还没发布。现在的软件里还没有。"
        },
        {
          "s": "ok",
          "t": "Pollen Robotics 官方出的情绪：一段头、身体、嘴的关键帧（每 0.1 秒一格），配一段叫声。不是单独的模型，平衡还是走路模型在管。"
        },
        {
          "s": "half",
          "t": "到时候要在「设置 → 软件更新 → 配套驱动更新」装 control.68：13 个情绪的文件会跟着装到卡上 /var/lib/robot/emotions/，主程序开机时读。不用下载、也不用在 Studio「动作」页导入，那里只收动作模型。"
        },
        {
          "s": "half",
          "t": "装好以后的用法：先按 Start 站好、开始走，在 Studio「动作」页「我的动作」的「情绪」里点「做」，也能绑到手柄键上。做的时候摇杆暂停，叫声从鸭子的喇叭出，一次做一个。"
        },
        {
          "s": "half",
          "t": "上面的视频是 Pollen 在自己的仿真里做的演示，不是飞特鸭子的实拍。飞特舵机上做出来的幅度和快慢会有差别；页面上的秒数按鸭子上那份关键帧算，跟视频不完全一样。"
        }
      ],
      "filesTitle": "官方原始文件",
      "files": [
        {
          "name": "keyframes/yes.json",
          "what": "官方关键帧：头、身体、嘴，每 0.1 秒一格",
          "size": "4 KB",
          "href": "https://raw.githubusercontent.com/pollen-robotics/microduck_emotions/431c73df8a9d3cb6b6067d09ced6c169fdfa59fd/keyframes/yes.json"
        },
        {
          "name": "sounds/yes.wav",
          "what": "官方叫声",
          "size": "75 KB",
          "href": "https://raw.githubusercontent.com/pollen-robotics/microduck_emotions/431c73df8a9d3cb6b6067d09ced6c169fdfa59fd/sounds/yes.wav"
        },
        {
          "name": "LICENSE",
          "what": "Apache-2.0 许可全文",
          "size": "11 KB",
          "href": "https://raw.githubusercontent.com/pollen-robotics/microduck_emotions/431c73df8a9d3cb6b6067d09ced6c169fdfa59fd/LICENSE"
        }
      ],
      "download": {
        "href": "https://github.com/pollen-robotics/microduck_emotions/archive/431c73df8a9d3cb6b6067d09ced6c169fdfa59fd.zip",
        "label": "下载官方原始文件 ↗",
        "external": true
      },
      "credit": {
        "author": "Pollen Robotics",
        "license": "Apache-2.0",
        "url": "https://github.com/pollen-robotics/microduck_emotions/tree/431c73df8a9d3cb6b6067d09ced6c169fdfa59fd",
        "text": "pollen-robotics/microduck_emotions · 提交 431c73d"
      },
      "retrainTitle": "想做一个自己的情绪？",
      "retrain": "格式很简单：每 0.1 秒一格，写头、身体、嘴相对站姿偏了多少，再配一段 WAV。不用训练模型，平衡交给走路模型。官方仓库里有格式说明，还有合成鸭子叫声的脚本。自己做的情绪，Studio 里现在还没有装到鸭子上的入口。",
      "retrainLink": {
        "href": "https://github.com/pollen-robotics/microduck_emotions/tree/431c73df8a9d3cb6b6067d09ced6c169fdfa59fd",
        "label": "看官方的格式说明"
      }
    },
    {
      "id": "emotion-yes_fast",
      "emotionId": "yes_fast",
      "name": "爽快答应",
      "source": "official",
      "type": "emotion",
      "desc": "利落地点头，短短地应一声。",
      "meta": "1.4 s",
      "bg": "#ECE9E1",
      "pills": [
        "关键帧 + 叫声",
        "1.4 s",
        "要配套驱动 control.68"
      ],
      "status": {
        "text": "下一版软件（2026.12.9）起能用",
        "kind": "dashed"
      },
      "media": {
        "label": "Pollen 官方演示",
        "audio": true,
        "original": "https://raw.githubusercontent.com/pollen-robotics/microduck_emotions/431c73df8a9d3cb6b6067d09ced6c169fdfa59fd/previews/yes_fast.mp4",
        "caption": "Pollen Robotics 官方仿真演示（有声音）。不是飞特鸭子的实拍，实际效果以鸭子上为准。"
      },
      "checksTitle": "在复刻版上怎么用",
      "checks": [
        {
          "s": "todo",
          "t": "下一版软件更新（2026.12.9）起能用，还没发布。现在的软件里还没有。"
        },
        {
          "s": "ok",
          "t": "Pollen Robotics 官方出的情绪：一段头、身体、嘴的关键帧（每 0.1 秒一格），配一段叫声。不是单独的模型，平衡还是走路模型在管。"
        },
        {
          "s": "half",
          "t": "到时候要在「设置 → 软件更新 → 配套驱动更新」装 control.68：13 个情绪的文件会跟着装到卡上 /var/lib/robot/emotions/，主程序开机时读。不用下载、也不用在 Studio「动作」页导入，那里只收动作模型。"
        },
        {
          "s": "half",
          "t": "装好以后的用法：先按 Start 站好、开始走，在 Studio「动作」页「我的动作」的「情绪」里点「做」，也能绑到手柄键上。做的时候摇杆暂停，叫声从鸭子的喇叭出，一次做一个。"
        },
        {
          "s": "half",
          "t": "上面的视频是 Pollen 在自己的仿真里做的演示，不是飞特鸭子的实拍。飞特舵机上做出来的幅度和快慢会有差别；页面上的秒数按鸭子上那份关键帧算，跟视频不完全一样。"
        }
      ],
      "filesTitle": "官方原始文件",
      "files": [
        {
          "name": "keyframes/yes_fast.json",
          "what": "官方关键帧：头、身体、嘴，每 0.1 秒一格",
          "size": "4 KB",
          "href": "https://raw.githubusercontent.com/pollen-robotics/microduck_emotions/431c73df8a9d3cb6b6067d09ced6c169fdfa59fd/keyframes/yes_fast.json"
        },
        {
          "name": "sounds/yes_fast.wav",
          "what": "官方叫声",
          "size": "64 KB",
          "href": "https://raw.githubusercontent.com/pollen-robotics/microduck_emotions/431c73df8a9d3cb6b6067d09ced6c169fdfa59fd/sounds/yes_fast.wav"
        },
        {
          "name": "LICENSE",
          "what": "Apache-2.0 许可全文",
          "size": "11 KB",
          "href": "https://raw.githubusercontent.com/pollen-robotics/microduck_emotions/431c73df8a9d3cb6b6067d09ced6c169fdfa59fd/LICENSE"
        }
      ],
      "download": {
        "href": "https://github.com/pollen-robotics/microduck_emotions/archive/431c73df8a9d3cb6b6067d09ced6c169fdfa59fd.zip",
        "label": "下载官方原始文件 ↗",
        "external": true
      },
      "credit": {
        "author": "Pollen Robotics",
        "license": "Apache-2.0",
        "url": "https://github.com/pollen-robotics/microduck_emotions/tree/431c73df8a9d3cb6b6067d09ced6c169fdfa59fd",
        "text": "pollen-robotics/microduck_emotions · 提交 431c73d"
      },
      "retrainTitle": "想做一个自己的情绪？",
      "retrain": "格式很简单：每 0.1 秒一格，写头、身体、嘴相对站姿偏了多少，再配一段 WAV。不用训练模型，平衡交给走路模型。官方仓库里有格式说明，还有合成鸭子叫声的脚本。自己做的情绪，Studio 里现在还没有装到鸭子上的入口。",
      "retrainLink": {
        "href": "https://github.com/pollen-robotics/microduck_emotions/tree/431c73df8a9d3cb6b6067d09ced6c169fdfa59fd",
        "label": "看官方的格式说明"
      }
    },
    {
      "id": "emotion-no",
      "emotionId": "no",
      "name": "摇头",
      "source": "official",
      "type": "emotion",
      "desc": "摇一下头，用两声叫声表示拒绝。",
      "meta": "1.7 s",
      "bg": "#FFD3A6",
      "pills": [
        "关键帧 + 叫声",
        "1.7 s",
        "要配套驱动 control.68"
      ],
      "status": {
        "text": "下一版软件（2026.12.9）起能用",
        "kind": "dashed"
      },
      "media": {
        "label": "Pollen 官方演示",
        "audio": true,
        "original": "https://raw.githubusercontent.com/pollen-robotics/microduck_emotions/431c73df8a9d3cb6b6067d09ced6c169fdfa59fd/previews/no.mp4",
        "caption": "Pollen Robotics 官方仿真演示（有声音）。不是飞特鸭子的实拍，实际效果以鸭子上为准。"
      },
      "checksTitle": "在复刻版上怎么用",
      "checks": [
        {
          "s": "todo",
          "t": "下一版软件更新（2026.12.9）起能用，还没发布。现在的软件里还没有。"
        },
        {
          "s": "ok",
          "t": "Pollen Robotics 官方出的情绪：一段头、身体、嘴的关键帧（每 0.1 秒一格），配一段叫声。不是单独的模型，平衡还是走路模型在管。"
        },
        {
          "s": "half",
          "t": "官方视频里的叫声有三种，鸭子上装的是其中一种。"
        },
        {
          "s": "half",
          "t": "到时候要在「设置 → 软件更新 → 配套驱动更新」装 control.68：13 个情绪的文件会跟着装到卡上 /var/lib/robot/emotions/，主程序开机时读。不用下载、也不用在 Studio「动作」页导入，那里只收动作模型。"
        },
        {
          "s": "half",
          "t": "装好以后的用法：先按 Start 站好、开始走，在 Studio「动作」页「我的动作」的「情绪」里点「做」，也能绑到手柄键上。做的时候摇杆暂停，叫声从鸭子的喇叭出，一次做一个。"
        },
        {
          "s": "half",
          "t": "上面的视频是 Pollen 在自己的仿真里做的演示，不是飞特鸭子的实拍。飞特舵机上做出来的幅度和快慢会有差别；页面上的秒数按鸭子上那份关键帧算，跟视频不完全一样。"
        }
      ],
      "filesTitle": "官方原始文件",
      "files": [
        {
          "name": "keyframes/no.json",
          "what": "官方关键帧：头、身体、嘴，每 0.1 秒一格",
          "size": "5 KB",
          "href": "https://raw.githubusercontent.com/pollen-robotics/microduck_emotions/431c73df8a9d3cb6b6067d09ced6c169fdfa59fd/keyframes/no.json"
        },
        {
          "name": "sounds/no_a.wav",
          "what": "官方叫声",
          "size": "138 KB",
          "href": "https://raw.githubusercontent.com/pollen-robotics/microduck_emotions/431c73df8a9d3cb6b6067d09ced6c169fdfa59fd/sounds/no_a.wav"
        },
        {
          "name": "sounds/no_b.wav",
          "what": "官方叫声",
          "size": "142 KB",
          "href": "https://raw.githubusercontent.com/pollen-robotics/microduck_emotions/431c73df8a9d3cb6b6067d09ced6c169fdfa59fd/sounds/no_b.wav"
        },
        {
          "name": "sounds/no_c.wav",
          "what": "官方叫声",
          "size": "150 KB",
          "href": "https://raw.githubusercontent.com/pollen-robotics/microduck_emotions/431c73df8a9d3cb6b6067d09ced6c169fdfa59fd/sounds/no_c.wav"
        },
        {
          "name": "LICENSE",
          "what": "Apache-2.0 许可全文",
          "size": "11 KB",
          "href": "https://raw.githubusercontent.com/pollen-robotics/microduck_emotions/431c73df8a9d3cb6b6067d09ced6c169fdfa59fd/LICENSE"
        }
      ],
      "download": {
        "href": "https://github.com/pollen-robotics/microduck_emotions/archive/431c73df8a9d3cb6b6067d09ced6c169fdfa59fd.zip",
        "label": "下载官方原始文件 ↗",
        "external": true
      },
      "credit": {
        "author": "Pollen Robotics",
        "license": "Apache-2.0",
        "url": "https://github.com/pollen-robotics/microduck_emotions/tree/431c73df8a9d3cb6b6067d09ced6c169fdfa59fd",
        "text": "pollen-robotics/microduck_emotions · 提交 431c73d"
      },
      "retrainTitle": "想做一个自己的情绪？",
      "retrain": "格式很简单：每 0.1 秒一格，写头、身体、嘴相对站姿偏了多少，再配一段 WAV。不用训练模型，平衡交给走路模型。官方仓库里有格式说明，还有合成鸭子叫声的脚本。自己做的情绪，Studio 里现在还没有装到鸭子上的入口。",
      "retrainLink": {
        "href": "https://github.com/pollen-robotics/microduck_emotions/tree/431c73df8a9d3cb6b6067d09ced6c169fdfa59fd",
        "label": "看官方的格式说明"
      }
    },
    {
      "id": "emotion-defiant",
      "emotionId": "defiant",
      "name": "不服气",
      "source": "official",
      "type": "emotion",
      "desc": "抬起嘴巴，左右各叫一声。",
      "meta": "2.1 s",
      "bg": "#FFC21F",
      "pills": [
        "关键帧 + 叫声",
        "2.1 s",
        "要配套驱动 control.68"
      ],
      "status": {
        "text": "下一版软件（2026.12.9）起能用",
        "kind": "dashed"
      },
      "media": {
        "label": "Pollen 官方演示",
        "audio": true,
        "original": "https://raw.githubusercontent.com/pollen-robotics/microduck_emotions/431c73df8a9d3cb6b6067d09ced6c169fdfa59fd/previews/defiant.mp4",
        "caption": "Pollen Robotics 官方仿真演示（有声音）。不是飞特鸭子的实拍，实际效果以鸭子上为准。"
      },
      "checksTitle": "在复刻版上怎么用",
      "checks": [
        {
          "s": "todo",
          "t": "下一版软件更新（2026.12.9）起能用，还没发布。现在的软件里还没有。"
        },
        {
          "s": "ok",
          "t": "Pollen Robotics 官方出的情绪：一段头、身体、嘴的关键帧（每 0.1 秒一格），配一段叫声。不是单独的模型，平衡还是走路模型在管。"
        },
        {
          "s": "half",
          "t": "到时候要在「设置 → 软件更新 → 配套驱动更新」装 control.68：13 个情绪的文件会跟着装到卡上 /var/lib/robot/emotions/，主程序开机时读。不用下载、也不用在 Studio「动作」页导入，那里只收动作模型。"
        },
        {
          "s": "half",
          "t": "装好以后的用法：先按 Start 站好、开始走，在 Studio「动作」页「我的动作」的「情绪」里点「做」，也能绑到手柄键上。做的时候摇杆暂停，叫声从鸭子的喇叭出，一次做一个。"
        },
        {
          "s": "half",
          "t": "上面的视频是 Pollen 在自己的仿真里做的演示，不是飞特鸭子的实拍。飞特舵机上做出来的幅度和快慢会有差别；页面上的秒数按鸭子上那份关键帧算，跟视频不完全一样。"
        }
      ],
      "filesTitle": "官方原始文件",
      "files": [
        {
          "name": "keyframes/defiant.json",
          "what": "官方关键帧：头、身体、嘴，每 0.1 秒一格",
          "size": "6 KB",
          "href": "https://raw.githubusercontent.com/pollen-robotics/microduck_emotions/431c73df8a9d3cb6b6067d09ced6c169fdfa59fd/keyframes/defiant.json"
        },
        {
          "name": "sounds/defiant.wav",
          "what": "官方叫声",
          "size": "131 KB",
          "href": "https://raw.githubusercontent.com/pollen-robotics/microduck_emotions/431c73df8a9d3cb6b6067d09ced6c169fdfa59fd/sounds/defiant.wav"
        },
        {
          "name": "LICENSE",
          "what": "Apache-2.0 许可全文",
          "size": "11 KB",
          "href": "https://raw.githubusercontent.com/pollen-robotics/microduck_emotions/431c73df8a9d3cb6b6067d09ced6c169fdfa59fd/LICENSE"
        }
      ],
      "download": {
        "href": "https://github.com/pollen-robotics/microduck_emotions/archive/431c73df8a9d3cb6b6067d09ced6c169fdfa59fd.zip",
        "label": "下载官方原始文件 ↗",
        "external": true
      },
      "credit": {
        "author": "Pollen Robotics",
        "license": "Apache-2.0",
        "url": "https://github.com/pollen-robotics/microduck_emotions/tree/431c73df8a9d3cb6b6067d09ced6c169fdfa59fd",
        "text": "pollen-robotics/microduck_emotions · 提交 431c73d"
      },
      "retrainTitle": "想做一个自己的情绪？",
      "retrain": "格式很简单：每 0.1 秒一格，写头、身体、嘴相对站姿偏了多少，再配一段 WAV。不用训练模型，平衡交给走路模型。官方仓库里有格式说明，还有合成鸭子叫声的脚本。自己做的情绪，Studio 里现在还没有装到鸭子上的入口。",
      "retrainLink": {
        "href": "https://github.com/pollen-robotics/microduck_emotions/tree/431c73df8a9d3cb6b6067d09ced6c169fdfa59fd",
        "label": "看官方的格式说明"
      }
    },
    {
      "id": "emotion-angry",
      "emotionId": "angry",
      "name": "生气",
      "source": "official",
      "type": "emotion",
      "desc": "昂头，连续甩头和叫几声。",
      "meta": "2.5 s",
      "bg": "#ECE9E1",
      "pills": [
        "关键帧 + 叫声",
        "2.5 s",
        "要配套驱动 control.68"
      ],
      "status": {
        "text": "下一版软件（2026.12.9）起能用",
        "kind": "dashed"
      },
      "media": {
        "label": "Pollen 官方演示",
        "audio": true,
        "original": "https://raw.githubusercontent.com/pollen-robotics/microduck_emotions/431c73df8a9d3cb6b6067d09ced6c169fdfa59fd/previews/angry.mp4",
        "caption": "Pollen Robotics 官方仿真演示（有声音）。不是飞特鸭子的实拍，实际效果以鸭子上为准。"
      },
      "checksTitle": "在复刻版上怎么用",
      "checks": [
        {
          "s": "todo",
          "t": "下一版软件更新（2026.12.9）起能用，还没发布。现在的软件里还没有。"
        },
        {
          "s": "ok",
          "t": "Pollen Robotics 官方出的情绪：一段头、身体、嘴的关键帧（每 0.1 秒一格），配一段叫声。不是单独的模型，平衡还是走路模型在管。"
        },
        {
          "s": "half",
          "t": "第一声叫时嘴张到最大（嘴里叼着东西会掉）。官方的叫声有两种，鸭子上装的是其中一种。"
        },
        {
          "s": "half",
          "t": "到时候要在「设置 → 软件更新 → 配套驱动更新」装 control.68：13 个情绪的文件会跟着装到卡上 /var/lib/robot/emotions/，主程序开机时读。不用下载、也不用在 Studio「动作」页导入，那里只收动作模型。"
        },
        {
          "s": "half",
          "t": "装好以后的用法：先按 Start 站好、开始走，在 Studio「动作」页「我的动作」的「情绪」里点「做」，也能绑到手柄键上。做的时候摇杆暂停，叫声从鸭子的喇叭出，一次做一个。"
        },
        {
          "s": "half",
          "t": "上面的视频是 Pollen 在自己的仿真里做的演示，不是飞特鸭子的实拍。飞特舵机上做出来的幅度和快慢会有差别；页面上的秒数按鸭子上那份关键帧算，跟视频不完全一样。"
        }
      ],
      "filesTitle": "官方原始文件",
      "files": [
        {
          "name": "keyframes/angry.json",
          "what": "官方关键帧：头、身体、嘴，每 0.1 秒一格",
          "size": "7 KB",
          "href": "https://raw.githubusercontent.com/pollen-robotics/microduck_emotions/431c73df8a9d3cb6b6067d09ced6c169fdfa59fd/keyframes/angry.json"
        },
        {
          "name": "sounds/angry_a.wav",
          "what": "官方叫声",
          "size": "220 KB",
          "href": "https://raw.githubusercontent.com/pollen-robotics/microduck_emotions/431c73df8a9d3cb6b6067d09ced6c169fdfa59fd/sounds/angry_a.wav"
        },
        {
          "name": "sounds/angry_b.wav",
          "what": "官方叫声",
          "size": "211 KB",
          "href": "https://raw.githubusercontent.com/pollen-robotics/microduck_emotions/431c73df8a9d3cb6b6067d09ced6c169fdfa59fd/sounds/angry_b.wav"
        },
        {
          "name": "LICENSE",
          "what": "Apache-2.0 许可全文",
          "size": "11 KB",
          "href": "https://raw.githubusercontent.com/pollen-robotics/microduck_emotions/431c73df8a9d3cb6b6067d09ced6c169fdfa59fd/LICENSE"
        }
      ],
      "download": {
        "href": "https://github.com/pollen-robotics/microduck_emotions/archive/431c73df8a9d3cb6b6067d09ced6c169fdfa59fd.zip",
        "label": "下载官方原始文件 ↗",
        "external": true
      },
      "credit": {
        "author": "Pollen Robotics",
        "license": "Apache-2.0",
        "url": "https://github.com/pollen-robotics/microduck_emotions/tree/431c73df8a9d3cb6b6067d09ced6c169fdfa59fd",
        "text": "pollen-robotics/microduck_emotions · 提交 431c73d"
      },
      "retrainTitle": "想做一个自己的情绪？",
      "retrain": "格式很简单：每 0.1 秒一格，写头、身体、嘴相对站姿偏了多少，再配一段 WAV。不用训练模型，平衡交给走路模型。官方仓库里有格式说明，还有合成鸭子叫声的脚本。自己做的情绪，Studio 里现在还没有装到鸭子上的入口。",
      "retrainLink": {
        "href": "https://github.com/pollen-robotics/microduck_emotions/tree/431c73df8a9d3cb6b6067d09ced6c169fdfa59fd",
        "label": "看官方的格式说明"
      }
    },
    {
      "id": "emotion-mock",
      "emotionId": "mock",
      "name": "调皮",
      "source": "official",
      "type": "emotion",
      "desc": "左右晃头，发出逗趣的声音。",
      "meta": "2.5 s",
      "bg": "#FFD3A6",
      "pills": [
        "关键帧 + 叫声",
        "2.5 s",
        "要配套驱动 control.68"
      ],
      "status": {
        "text": "下一版软件（2026.12.9）起能用",
        "kind": "dashed"
      },
      "media": {
        "label": "Pollen 官方演示",
        "audio": true,
        "original": "https://raw.githubusercontent.com/pollen-robotics/microduck_emotions/431c73df8a9d3cb6b6067d09ced6c169fdfa59fd/previews/mock.mp4",
        "caption": "Pollen Robotics 官方仿真演示（有声音）。不是飞特鸭子的实拍，实际效果以鸭子上为准。"
      },
      "checksTitle": "在复刻版上怎么用",
      "checks": [
        {
          "s": "todo",
          "t": "下一版软件更新（2026.12.9）起能用，还没发布。现在的软件里还没有。"
        },
        {
          "s": "ok",
          "t": "Pollen Robotics 官方出的情绪：一段头、身体、嘴的关键帧（每 0.1 秒一格），配一段叫声。不是单独的模型，平衡还是走路模型在管。"
        },
        {
          "s": "half",
          "t": "到时候要在「设置 → 软件更新 → 配套驱动更新」装 control.68：13 个情绪的文件会跟着装到卡上 /var/lib/robot/emotions/，主程序开机时读。不用下载、也不用在 Studio「动作」页导入，那里只收动作模型。"
        },
        {
          "s": "half",
          "t": "装好以后的用法：先按 Start 站好、开始走，在 Studio「动作」页「我的动作」的「情绪」里点「做」，也能绑到手柄键上。做的时候摇杆暂停，叫声从鸭子的喇叭出，一次做一个。"
        },
        {
          "s": "half",
          "t": "上面的视频是 Pollen 在自己的仿真里做的演示，不是飞特鸭子的实拍。飞特舵机上做出来的幅度和快慢会有差别；页面上的秒数按鸭子上那份关键帧算，跟视频不完全一样。"
        }
      ],
      "filesTitle": "官方原始文件",
      "files": [
        {
          "name": "keyframes/mock.json",
          "what": "官方关键帧：头、身体、嘴，每 0.1 秒一格",
          "size": "7 KB",
          "href": "https://raw.githubusercontent.com/pollen-robotics/microduck_emotions/431c73df8a9d3cb6b6067d09ced6c169fdfa59fd/keyframes/mock.json"
        },
        {
          "name": "sounds/mock.wav",
          "what": "官方叫声",
          "size": "193 KB",
          "href": "https://raw.githubusercontent.com/pollen-robotics/microduck_emotions/431c73df8a9d3cb6b6067d09ced6c169fdfa59fd/sounds/mock.wav"
        },
        {
          "name": "LICENSE",
          "what": "Apache-2.0 许可全文",
          "size": "11 KB",
          "href": "https://raw.githubusercontent.com/pollen-robotics/microduck_emotions/431c73df8a9d3cb6b6067d09ced6c169fdfa59fd/LICENSE"
        }
      ],
      "download": {
        "href": "https://github.com/pollen-robotics/microduck_emotions/archive/431c73df8a9d3cb6b6067d09ced6c169fdfa59fd.zip",
        "label": "下载官方原始文件 ↗",
        "external": true
      },
      "credit": {
        "author": "Pollen Robotics",
        "license": "Apache-2.0",
        "url": "https://github.com/pollen-robotics/microduck_emotions/tree/431c73df8a9d3cb6b6067d09ced6c169fdfa59fd",
        "text": "pollen-robotics/microduck_emotions · 提交 431c73d"
      },
      "retrainTitle": "想做一个自己的情绪？",
      "retrain": "格式很简单：每 0.1 秒一格，写头、身体、嘴相对站姿偏了多少，再配一段 WAV。不用训练模型，平衡交给走路模型。官方仓库里有格式说明，还有合成鸭子叫声的脚本。自己做的情绪，Studio 里现在还没有装到鸭子上的入口。",
      "retrainLink": {
        "href": "https://github.com/pollen-robotics/microduck_emotions/tree/431c73df8a9d3cb6b6067d09ced6c169fdfa59fd",
        "label": "看官方的格式说明"
      }
    },
    {
      "id": "emotion-excited",
      "emotionId": "excited",
      "name": "兴奋",
      "source": "official",
      "type": "emotion",
      "desc": "越来越快地摆头，身体跟着起伏。",
      "meta": "3.3 s",
      "bg": "#FFC21F",
      "pills": [
        "关键帧 + 叫声",
        "3.3 s",
        "要配套驱动 control.68"
      ],
      "status": {
        "text": "下一版软件（2026.12.9）起能用",
        "kind": "dashed"
      },
      "media": {
        "label": "Pollen 官方演示",
        "audio": true,
        "original": "https://raw.githubusercontent.com/pollen-robotics/microduck_emotions/431c73df8a9d3cb6b6067d09ced6c169fdfa59fd/previews/excited.mp4",
        "caption": "Pollen Robotics 官方仿真演示（有声音）。不是飞特鸭子的实拍，实际效果以鸭子上为准。"
      },
      "checksTitle": "在复刻版上怎么用",
      "checks": [
        {
          "s": "todo",
          "t": "下一版软件更新（2026.12.9）起能用，还没发布。现在的软件里还没有。"
        },
        {
          "s": "ok",
          "t": "Pollen Robotics 官方出的情绪：一段头、身体、嘴的关键帧（每 0.1 秒一格），配一段叫声。不是单独的模型，平衡还是走路模型在管。"
        },
        {
          "s": "half",
          "t": "到时候要在「设置 → 软件更新 → 配套驱动更新」装 control.68：13 个情绪的文件会跟着装到卡上 /var/lib/robot/emotions/，主程序开机时读。不用下载、也不用在 Studio「动作」页导入，那里只收动作模型。"
        },
        {
          "s": "half",
          "t": "装好以后的用法：先按 Start 站好、开始走，在 Studio「动作」页「我的动作」的「情绪」里点「做」，也能绑到手柄键上。做的时候摇杆暂停，叫声从鸭子的喇叭出，一次做一个。"
        },
        {
          "s": "half",
          "t": "上面的视频是 Pollen 在自己的仿真里做的演示，不是飞特鸭子的实拍。飞特舵机上做出来的幅度和快慢会有差别；页面上的秒数按鸭子上那份关键帧算，跟视频不完全一样。"
        }
      ],
      "filesTitle": "官方原始文件",
      "files": [
        {
          "name": "keyframes/excited.json",
          "what": "官方关键帧：头、身体、嘴，每 0.1 秒一格",
          "size": "9 KB",
          "href": "https://raw.githubusercontent.com/pollen-robotics/microduck_emotions/431c73df8a9d3cb6b6067d09ced6c169fdfa59fd/keyframes/excited.json"
        },
        {
          "name": "sounds/excited.wav",
          "what": "官方叫声",
          "size": "266 KB",
          "href": "https://raw.githubusercontent.com/pollen-robotics/microduck_emotions/431c73df8a9d3cb6b6067d09ced6c169fdfa59fd/sounds/excited.wav"
        },
        {
          "name": "LICENSE",
          "what": "Apache-2.0 许可全文",
          "size": "11 KB",
          "href": "https://raw.githubusercontent.com/pollen-robotics/microduck_emotions/431c73df8a9d3cb6b6067d09ced6c169fdfa59fd/LICENSE"
        }
      ],
      "download": {
        "href": "https://github.com/pollen-robotics/microduck_emotions/archive/431c73df8a9d3cb6b6067d09ced6c169fdfa59fd.zip",
        "label": "下载官方原始文件 ↗",
        "external": true
      },
      "credit": {
        "author": "Pollen Robotics",
        "license": "Apache-2.0",
        "url": "https://github.com/pollen-robotics/microduck_emotions/tree/431c73df8a9d3cb6b6067d09ced6c169fdfa59fd",
        "text": "pollen-robotics/microduck_emotions · 提交 431c73d"
      },
      "retrainTitle": "想做一个自己的情绪？",
      "retrain": "格式很简单：每 0.1 秒一格，写头、身体、嘴相对站姿偏了多少，再配一段 WAV。不用训练模型，平衡交给走路模型。官方仓库里有格式说明，还有合成鸭子叫声的脚本。自己做的情绪，Studio 里现在还没有装到鸭子上的入口。",
      "retrainLink": {
        "href": "https://github.com/pollen-robotics/microduck_emotions/tree/431c73df8a9d3cb6b6067d09ced6c169fdfa59fd",
        "label": "看官方的格式说明"
      }
    },
    {
      "id": "emotion-impatient",
      "emotionId": "impatient",
      "name": "不耐烦",
      "source": "official",
      "type": "emotion",
      "desc": "快速摇头、晃身，催促一下。",
      "meta": "2.5 s",
      "bg": "#ECE9E1",
      "pills": [
        "关键帧 + 叫声",
        "2.5 s",
        "要配套驱动 control.68"
      ],
      "status": {
        "text": "下一版软件（2026.12.9）起能用",
        "kind": "dashed"
      },
      "media": {
        "label": "Pollen 官方演示",
        "audio": true,
        "original": "https://raw.githubusercontent.com/pollen-robotics/microduck_emotions/431c73df8a9d3cb6b6067d09ced6c169fdfa59fd/previews/impatient.mp4",
        "caption": "Pollen Robotics 官方仿真演示（有声音）。不是飞特鸭子的实拍，实际效果以鸭子上为准。"
      },
      "checksTitle": "在复刻版上怎么用",
      "checks": [
        {
          "s": "todo",
          "t": "下一版软件更新（2026.12.9）起能用，还没发布。现在的软件里还没有。"
        },
        {
          "s": "ok",
          "t": "Pollen Robotics 官方出的情绪：一段头、身体、嘴的关键帧（每 0.1 秒一格），配一段叫声。不是单独的模型，平衡还是走路模型在管。"
        },
        {
          "s": "half",
          "t": "到时候要在「设置 → 软件更新 → 配套驱动更新」装 control.68：13 个情绪的文件会跟着装到卡上 /var/lib/robot/emotions/，主程序开机时读。不用下载、也不用在 Studio「动作」页导入，那里只收动作模型。"
        },
        {
          "s": "half",
          "t": "装好以后的用法：先按 Start 站好、开始走，在 Studio「动作」页「我的动作」的「情绪」里点「做」，也能绑到手柄键上。做的时候摇杆暂停，叫声从鸭子的喇叭出，一次做一个。"
        },
        {
          "s": "half",
          "t": "上面的视频是 Pollen 在自己的仿真里做的演示，不是飞特鸭子的实拍。飞特舵机上做出来的幅度和快慢会有差别；页面上的秒数按鸭子上那份关键帧算，跟视频不完全一样。"
        }
      ],
      "filesTitle": "官方原始文件",
      "files": [
        {
          "name": "keyframes/impatient.json",
          "what": "官方关键帧：头、身体、嘴，每 0.1 秒一格",
          "size": "7 KB",
          "href": "https://raw.githubusercontent.com/pollen-robotics/microduck_emotions/431c73df8a9d3cb6b6067d09ced6c169fdfa59fd/keyframes/impatient.json"
        },
        {
          "name": "sounds/impatient.wav",
          "what": "官方叫声",
          "size": "216 KB",
          "href": "https://raw.githubusercontent.com/pollen-robotics/microduck_emotions/431c73df8a9d3cb6b6067d09ced6c169fdfa59fd/sounds/impatient.wav"
        },
        {
          "name": "LICENSE",
          "what": "Apache-2.0 许可全文",
          "size": "11 KB",
          "href": "https://raw.githubusercontent.com/pollen-robotics/microduck_emotions/431c73df8a9d3cb6b6067d09ced6c169fdfa59fd/LICENSE"
        }
      ],
      "download": {
        "href": "https://github.com/pollen-robotics/microduck_emotions/archive/431c73df8a9d3cb6b6067d09ced6c169fdfa59fd.zip",
        "label": "下载官方原始文件 ↗",
        "external": true
      },
      "credit": {
        "author": "Pollen Robotics",
        "license": "Apache-2.0",
        "url": "https://github.com/pollen-robotics/microduck_emotions/tree/431c73df8a9d3cb6b6067d09ced6c169fdfa59fd",
        "text": "pollen-robotics/microduck_emotions · 提交 431c73d"
      },
      "retrainTitle": "想做一个自己的情绪？",
      "retrain": "格式很简单：每 0.1 秒一格，写头、身体、嘴相对站姿偏了多少，再配一段 WAV。不用训练模型，平衡交给走路模型。官方仓库里有格式说明，还有合成鸭子叫声的脚本。自己做的情绪，Studio 里现在还没有装到鸭子上的入口。",
      "retrainLink": {
        "href": "https://github.com/pollen-robotics/microduck_emotions/tree/431c73df8a9d3cb6b6067d09ced6c169fdfa59fd",
        "label": "看官方的格式说明"
      }
    },
    {
      "id": "emotion-laugh",
      "emotionId": "laugh",
      "name": "大笑",
      "source": "official",
      "type": "emotion",
      "desc": "抬头晃身，发出一串笑声。",
      "meta": "2.9 s",
      "bg": "#FFD3A6",
      "pills": [
        "关键帧 + 叫声",
        "2.9 s",
        "要配套驱动 control.68"
      ],
      "status": {
        "text": "下一版软件（2026.12.9）起能用",
        "kind": "dashed"
      },
      "media": {
        "label": "Pollen 官方演示",
        "audio": true,
        "original": "https://raw.githubusercontent.com/pollen-robotics/microduck_emotions/431c73df8a9d3cb6b6067d09ced6c169fdfa59fd/previews/laugh.mp4",
        "caption": "Pollen Robotics 官方仿真演示（有声音）。不是飞特鸭子的实拍，实际效果以鸭子上为准。"
      },
      "checksTitle": "在复刻版上怎么用",
      "checks": [
        {
          "s": "todo",
          "t": "下一版软件更新（2026.12.9）起能用，还没发布。现在的软件里还没有。"
        },
        {
          "s": "ok",
          "t": "Pollen Robotics 官方出的情绪：一段头、身体、嘴的关键帧（每 0.1 秒一格），配一段叫声。不是单独的模型，平衡还是走路模型在管。"
        },
        {
          "s": "half",
          "t": "到时候要在「设置 → 软件更新 → 配套驱动更新」装 control.68：13 个情绪的文件会跟着装到卡上 /var/lib/robot/emotions/，主程序开机时读。不用下载、也不用在 Studio「动作」页导入，那里只收动作模型。"
        },
        {
          "s": "half",
          "t": "装好以后的用法：先按 Start 站好、开始走，在 Studio「动作」页「我的动作」的「情绪」里点「做」，也能绑到手柄键上。做的时候摇杆暂停，叫声从鸭子的喇叭出，一次做一个。"
        },
        {
          "s": "half",
          "t": "上面的视频是 Pollen 在自己的仿真里做的演示，不是飞特鸭子的实拍。飞特舵机上做出来的幅度和快慢会有差别；页面上的秒数按鸭子上那份关键帧算，跟视频不完全一样。"
        }
      ],
      "filesTitle": "官方原始文件",
      "files": [
        {
          "name": "keyframes/laugh.json",
          "what": "官方关键帧：头、身体、嘴，每 0.1 秒一格",
          "size": "8 KB",
          "href": "https://raw.githubusercontent.com/pollen-robotics/microduck_emotions/431c73df8a9d3cb6b6067d09ced6c169fdfa59fd/keyframes/laugh.json"
        },
        {
          "name": "sounds/laugh.wav",
          "what": "官方叫声",
          "size": "227 KB",
          "href": "https://raw.githubusercontent.com/pollen-robotics/microduck_emotions/431c73df8a9d3cb6b6067d09ced6c169fdfa59fd/sounds/laugh.wav"
        },
        {
          "name": "LICENSE",
          "what": "Apache-2.0 许可全文",
          "size": "11 KB",
          "href": "https://raw.githubusercontent.com/pollen-robotics/microduck_emotions/431c73df8a9d3cb6b6067d09ced6c169fdfa59fd/LICENSE"
        }
      ],
      "download": {
        "href": "https://github.com/pollen-robotics/microduck_emotions/archive/431c73df8a9d3cb6b6067d09ced6c169fdfa59fd.zip",
        "label": "下载官方原始文件 ↗",
        "external": true
      },
      "credit": {
        "author": "Pollen Robotics",
        "license": "Apache-2.0",
        "url": "https://github.com/pollen-robotics/microduck_emotions/tree/431c73df8a9d3cb6b6067d09ced6c169fdfa59fd",
        "text": "pollen-robotics/microduck_emotions · 提交 431c73d"
      },
      "retrainTitle": "想做一个自己的情绪？",
      "retrain": "格式很简单：每 0.1 秒一格，写头、身体、嘴相对站姿偏了多少，再配一段 WAV。不用训练模型，平衡交给走路模型。官方仓库里有格式说明，还有合成鸭子叫声的脚本。自己做的情绪，Studio 里现在还没有装到鸭子上的入口。",
      "retrainLink": {
        "href": "https://github.com/pollen-robotics/microduck_emotions/tree/431c73df8a9d3cb6b6067d09ced6c169fdfa59fd",
        "label": "看官方的格式说明"
      }
    }
  ];
})(window.PLAZA);
