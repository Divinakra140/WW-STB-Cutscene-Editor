# **WW-STB-Cutscene-Editor**

<img width="1491" height="869" alt="STB" src="https://github.com/user-attachments/assets/1648637f-36f0-4bc9-b873-8e9d9a479cb1" />



- There are two kinds of cutscenes in Wind Waker, STB (live, difficult to mod, smaller file size) and prerendered (thp movie files, easier to mod, large file size) This Repo is focued on STB cutscenes while [the other repo is for modding prerendered cutscenes](https://github.com/Divinakra140/Wind-Waker-MP4-THP-Converter). There are only two prerendered thp movies in the game: the intro tapestry and the credits at the end. The rest of the in game cutscenes are STB.
- The live cutscenes come in the form of a demo.arc inside the files/res/object folder. The STB file usually sits inside the demo.arc and the data inside an STB file changes where people stand, how the camera moves and when a sound plays. 
- STB's are data files that no one knew how to read, until the section of the main.dol was decompiled that control cutscenes which told me how STB's work. So I made a tool that can convert the STB into plain text and back, as well as a blender add-on that takes all your visual scenes made and converts them into that same text, then back to stb then back to an a demo.arc.
- This tool contains two different types of STB editing: plain text (only useful for small changes) and blender scenes (better for changing an entire cutscene to something very different).
- The Blender part is an add-on. It opens a real cutscene in Blender, with the characters, their movements and the map around them. You move the camera and the actors, and then save it for the game. You can also pose the characters yourself. The add-on gives them their real bones from the game with one click, so you don't have to rig anything. It makes the .stb, the .bck and the finished .arc file.

## What you need

- You need Python 3, which is free at python.org, and the files of your own copy of the game. There are no game files in here. For the add-on you also need Blender. It was tested with Blender 2.79 and 4.5, and with the USA version of the game.
- You need to know how to make a cutscene in blender. This tool won't create blender videos for you, it will rely on you to do that part. What this tool does for you is put those blender cutscenes into the game files as compatible archives.

## How to start

- Download WW-STB-Cutscene-Editor.zip from the Releases page and unpack it. Everything else is explained in the file "How to use it.txt".
- In Blender 2.79, press "Save User Settings" after you switch the add-on on. Otherwise it's switched off again the next time you start Blender.
- If you downloaded the source instead, run make_zips.py once. It makes the zip for Blender.

## How to open a cutscene with its map

- Extract the whole game first. In Dolphin, right-click the game, go to Properties, then Filesystem, right-click the disc and pick Extract Entire Disc. You can also use [GCFT](https://github.com/LagoLunatic/GCFT) to extract the entire game.
- In the Blender add-on, press "Open a cutscene" and pick a Demo .arc file that is inside of the extracted game, in files/res/Object. The tool finds the map this cutscene takes place in, shows it, and puts the scene in the right spot.
- Your view starts where the camera of the cutscene is. If you get lost in the map, press "Go to the scene". If you select an actor first, the button brings you to that actor.
- Warning: if you pick a Demo .arc file on its own, away from an extracted game, the tool can't find the map. You only see the characters in Blender without any map. Then you have to press "Show a map" and pick the map yourself. Pick the room, like Room0.arc from a folder in files/res/Stage, and leave Stage.arc next to it, because it says where the scene starts. Make sure to pick the right room or the room you already changed the cutscene to in [Winditor](https://github.com/LordNed/Winditor), see below...
- Not every model of a cutscene is inside of its Demo .arc file. Main characters like Link or Zelda have a file of their own, like Link.arc or Pz.arc. If the add-on can't find one of them, you see a simple white figure instead, and a window tells you which files are missing. This is normal, and nothing is wrong with your .arc file.
- This happens if you open a cutscene from a folder that only has the files you changed. In that window you can pick a complete extracted game, for example the original one. You only have to do this once.
- Your own files always come first. Only the characters and maps that are missing come from the complete game, and nothing in it gets changed. You can change it later under "Game" in the panel.
- A new cutscene that no map of the game plays yet also opens without a map, so you have to pick one with "Show a map".

## What the characters wear and hold

- The actors have all their parts, like heads, hair, hands, masks and tails, in the same place where the game puts them. They also move with the bones when you pose an actor yourself.
- Select an actor and look under "What it wears and holds". There you can show or hide its weapons and other things with one click. Link has his swords, shields, items and other hands there.
- This is only to see how it looks in Blender. The code of the game decides what an actor holds in the cutscene.

## How to change colors over time

- A .brk file changes the colors of a model over time, and it can also make something appear, disappear or glow. You can change these colors right in your cutscene.
- Select an actor. If it shows a color animation at this moment, you see its name under "Colors" in the panel. Press "Change these colors", and its keys are in the timeline, at the moments of the scene where you see them.
- Go to a moment, pick a color or change the alpha, and press the button next to it to make a key. Press it again to take the key away. "Make keys by itself" also works for colors.
- Alpha says how much of something you can see. For most things 0.00 is invisible and 1.00 is all there. For a few, like the stone around Ganondorf, it's the other way around.
- "Add a color" lists all the other colors of the model that you can change. The game mixes several colors for one material, so try them and look at the model.
- "New color animation" makes your own for the selected actor, starting at the moment you are at. "Colors from here on" gives it one that is in the .arc file already.
- "By itself" means it runs from that moment on, whatever the actor does. "Together with the movement" means it starts over when the actor starts another movement, and stops when the actor stands still.
- The button with the X at the top takes the colors off again. The .brk file stays in the .arc, so you can use it again.
- If several actors use the same .brk file, the change shows on all of them.
- The game only makes room for the colors of an actor when it gets its model. The add-on takes care of that when you save. That's why you can see room_for_colors.brk in the text.
- This works for the objects and characters that have their model in the Demo .arc file, called d_act and a number. Link, Zelda and the others with their own .arc files don't take colors from a cutscene.

## How to save it from Blender

- Press "Save for the game". A window asks you if you want a separate .arc file, or if the one you opened gets replaced.
- The first time, you also pick a folder for your cutscene files when you press the button at the bottom. Only replacing the file without a backup doesn't need one. Pick a folder outside of your game, for example in Documents. You only have to do this once, and you can change it later under "Saved in" in the panel.
- Every cutscene you save gets its own folder in there, like "Demo43 cutscene", with its text, the original .arc file, the new one and your backups.
- "Make a separate .arc file" leaves the file you opened alone. The new one is in the folder "new" inside the folder of the cutscene, and your game doesn't change until you copy it into the game yourself.
- "Replace the .arc file I opened" writes the scene right into that file, so there is no second one. It will never be the same again, and you can't undo it in Blender. If you switch off the backup, a second window asks you if you are sure. With the backup on, the folder you pick is only for the backup and your text. The .arc file stays where it is. Leave "Keep a backup of the old file" on. The very first version is always kept in the folder "original", and later ones go into the folder "backup".
- If you made a movement for Link, LkD00.arc or LkD01.arc is saved the same way, because his movements are in there.
- Save your .blend file too. The bones of the actors you posed are only in there, and you need them if you want to change a movement later.

## How to put it into the game

- If you made a separate .arc file, copy it from the folder "new" over the old one in files/res/Object of your extracted game. Keep a copy of the old one first.
- If there is also a LkD00.arc or LkD01.arc in the folder "new", copy that one too. Link needs it for his new movement. Do this before you start with the next cutscene, so nothing gets lost.
- If you replaced the .arc file inside of your extracted game, it's already in there.
- Dolphin can play the extracted game right away if you open main.dol in the folder sys. To make an ISO again, use [GCFT](https://github.com/LagoLunatic/GCFT).
- The Blender add-on saves nothing extra in your game folder. Only the text tool without Blender still makes its folder next to the .arc file. If you use that one, or an older version of the add-on, move the folder that ends with "cutscene" out of files/res/Object before you make an ISO, so the ISO doesn't get bigger for nothing. If you put it into your cutscenes folder, the add-on finds it there.

## How to play a cutscene in another map

- If you only change a cutscene and it stays in its own map, you don't need any of this. Just put your new Demo .arc file into the game.
- A Demo .arc file doesn't know its map. The map knows its cutscene. So to move a cutscene to another map, you have to change that map, and this tool doesn't do that. You can do it in [Winditor](https://github.com/LordNed/Winditor).
- In the room, set the cutscene archive number to the number of your Demo file, like 43 for Demo43.arc. There is one number for each layer, and a layer is one state of the story.
- In the events of the map, make an event that plays the cutscene. It needs an actor called PACKAGE with an action called PLAY, and FileName is the name of the .stb file. OffsetPos and OffsetAngY say where in the map the scene starts and which way it is turned.
- Give this event to the point where Link enters the map, or to an event trigger in the room. That starts the cutscene.
- Something has to bring the player to that map and that layer, like an exit or the end of another event.
- The easiest way is to look at a map of the game that already plays a cutscene and do it the same way.

## Cutscenes that need a code change

- This is only about moving them to another map. Changing them in their own map needs no code.
- The code of the game sends the player to some cutscenes, and the name of the map is written in the code, in main.dol or in a .rel file. These are Demo01, 02, 05, 19, 28, 31, 35, 36, 42, 43, 48 and 51. If you want them in another map, that part of the code has to change too.
- Demo42 and Demo43, before and after the fight with Ganondorf, need the most. Their rain, lightning and blue water only work in the map GTower.
- For Demo06, 08, 21, 23, 34, 41 and 44, the code looks for the event by its name. Keep the name of the event, and if objects or characters in the map belong to the scene, bring them along.
- This list was made by searching the USA version of the game. The game has 42 Demo files with cutscenes. The other 23 only seem to need changes in the map in winditor described above, but it's possible that something is missing here.

## Good to know

- The .arc file that you open doesn't change until you save with "Replace the .arc file I opened".
- When you pose an actor, don't delete or rename its bones. The game needs all of them.
- A cutscene can have up to 32 actors. Don't add very big models, because the game doesn't have much memory for a cutscene.
- The eyes always look straight ahead in Blender. In the game they move.
- Color animations (.brk) play in Blender too, for example when Ganondorf turns to stone in Demo43.arc or when something glows. In new versions of Blender, use the Material Preview view to see a smooth fade. The normal solid view shows it with small dots.
- To change the colors of a model outside of a cutscene, use [WW-BCK-Animation-Editor](https://github.com/Divinakra140/WW-BCK-Animation-Editor).
- Sounds, words and particles are not shown in Blender, but you can change the sounds and particles in the text of the STB file that is saved when you save the demo.arc somewhere on your computer. Just go to the folder that this blender add on saves which will have an STB text file in it, then go into the text file, edit what you want to edit, then save and then open the cutscene in the blender add on again and select "Read the text again", then save the demo.arc again. The words people say are in another file of the game bmgres.arc. The small scenes that are stored in the maps, like opening a door, are not .stb files. Winditor can edit those.

## License

- You can use, change and share this tool for free. If you share a changed version, share its source under the same license too. The full text is in the file LICENSE, which is the GNU General Public License, version 3.

## Thank you

- The meaning of all the numbers within the .stb file came from studying the decompiled main.dol parts that control cutscenes so credits go to the people who decompile The Wind Waker such as LagoLunatic. You find them at [github.com/zeldaret/tww](https://github.com/zeldaret/tww). This tool would not be possible without their hard work and dedication to the project.
