# **WW-STB-Cutscene-Editor**

- This is a little tool for editing the cutscenes of The Legend of Zelda: The Wind Waker for the GameCube.
- It turns the .stb scenes of the game into plain text and back. You can change where people stand, how the camera moves and when a sound plays, and you can add your own actors, models and movements.
- It also comes with a Blender add-on. It opens a real cutscene in Blender, with the characters, their movements and the map around them. You move the camera and the actors, or give a character bones and pose it yourself, and then save it for the game. It makes the .stb, the .bck and the finished .arc file.

## What you need

- You need Python 3, which is free at python.org, and the files of your own copy of the game. There are no game files in here. For the add-on you also need Blender. It was tested with Blender 2.79 and 4.5, and with the USA version of the game.
- You need to know how to make a cutscene in blender. This tool won't create blender videos for you, it will rely on you to do that part. What this tool does for you is put those blender cutscenes into the game files as compatible archives.

## How to start

- Download WW-STB-Cutscene-Editor.zip from the Releases page and unpack it. Everything else is explained in the file "How to use it.txt".
- If you downloaded the source instead, run make_zips.py once. It makes the zip for Blender.

## How to see the map

- A Demo .arc file only has the characters, their movements and the camera. The map is not in it, so at first you see the characters without anything around them.
- Press "Show a map" in the Blender add-on and pick the room where the scene takes place, like Room0.arc from a folder in files/res/Stage of your extracted game. The map shows up in Blender, and the add-on puts the scene in the right spot. Leave Stage.arc in the same folder, because it says where the scene starts.
- You have to know which map the scene belongs to. If you pick the wrong one, the add-on tells you that this map doesn't say where the scene starts.
- This only shows the map. It doesn't change where the scene takes place in the game. For that, you have to change the files of the map, and Winditor is a good place to start.

## What it can't do yet

- Sounds, words and particles are not shown in Blender, but you can change the sounds and particles in the text. The words people say are in another file of the game. The small scenes that are stored in the maps, like opening a door, are not .stb files. Winditor can edit those.

## License

- You can use, change and share this tool for free. If you share a changed version, share its source under the same license too. The full text is in the file LICENSE, which is the GNU General Public License, version 3.

## Thank you

- The meaning of all the numbers within the .stb file came from studying the decompiled main.dol parts that control cutscenes so credits go to the people who decompile The Wind Waker such as LagoLunatic. You find them at [github.com/zeldaret/tww](https://github.com/zeldaret/tww). This tool would not be possible without their hard work and dedication to the project.
