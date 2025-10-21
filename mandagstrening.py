#!/usr/bin/env python3
from pathlib import Path
import subprocess
import os
import eyed3
import yaml
import shutil
import argparse
import sox
import random
eyed3.log.setLevel("ERROR")

def parse_args_config():
    # Construct the argument parser
    parser = argparse.ArgumentParser()
    parser.add_argument('--playlist', required = True,
                        help='Link to public Spotify playlist')
    parser.add_argument('--delete_folder', action='store_true',
                        help='Delete temporary files and folders. Use without arguement.')
    parser.add_argument('--playlist_name', default = "Mandagstrening",
                        help='Name of playlist')
    parser.add_argument('--song_duration', type = int, default = 45,
                        help='Duration of each song, [m:s], default = 45')
    parser.add_argument('--pause_duration', type = int, default = 15,
                        help='Duration of pause between each song, [m:s], default = 15')
    parser.add_argument('--sets', type = int, default = 3,
                        help='Number of sets to split up playlist into multiple parts, default = 3')
    parser.add_argument('--playlist_length', type = int, default = None,
                        help='Number of total songs in the finished playlist, default = playlist number')
    parser.add_argument('--randomize', action = 'store_true',
                        help='Randomize order of songs. Use without arguement.')
    args = parser.parse_args()
    return args

def download_spotify_playlist(media_path, link):
    if not os.path.exists(media_path):
        os.makedirs(media_path)
    
    os.chdir(media_path)
    output = subprocess.run(['spotdl', '--playlist-numbering', link])
    os.chdir("..")
    return

def edit_media_config_file(media_config_path, files):
    config_dict = {}
    for file in files:
        config_dict[file] = {'start_time': 0}
    with open(media_config_path, 'w') as f:
        yaml.dump(config_dict, f, sort_keys=False, allow_unicode=True)
    cont = input("When you are finished editing and saving " + media_config_path + ", type 'y': ")
    if cont == 'y'.lower():
        return
    else:
        exit

def find_media_filenames(media_path):
    unsortedf = []
    for (dirpath, dirnames, filenames) in os.walk(media_path):
        unsortedf.extend(filenames)
        break
    nr_of_spotify_songs = len(filenames)
    sortedf = [None]*nr_of_spotify_songs
    for file in unsortedf:
        filepath = media_path + '/' + file
        track = eyed3.load(filepath)
        track_num = track.tag.track_num.count
        sortedf[track_num-1] = file
    return list(sortedf), nr_of_spotify_songs     

def extract_media_config(ymlfile):
    with open(ymlfile, "r") as f:
        media_config = yaml.safe_load(f)
    return media_config

def delete_temp_folder(folder_path):
    shutil.rmtree(folder_path)
    return

def up_one_dir(file_path):
    try:
        parent_dir = Path(file_path).parents[1]
        dst_file = os.path.join(parent_dir, os.path.basename(file_path))
        if os.path.exists(dst_file):
            os.remove(dst_file)
        shutil.move(file_path, parent_dir)
    except IndexError:
        # no upper directory
        pass
    return

def trim_tracks(media_path, temp_path, file, song_duration, start_time, iteration):
    if not os.path.exists(temp_path):
        os.makedirs(temp_path)
    input_path = media_path + '/' + file
    output_path = temp_path + "/trimmed" + str(iteration) + ".mp3"
    output = subprocess.run(['sox', input_path, output_path,
    # trim
    "trim", str(start_time), str(song_duration)])
    return output_path

def fade_pad_volume_tracks(media_path, pause_duration, gain, iteration):
    input_path = media_path + '/' + "trimmed" + str(iteration) + ".mp3"
    output_path = media_path + "/out" + str(iteration) + ".mp3"
    # Force output sample-rate to 44100 to avoid mismatched sample-rate errors
    # sox usage: sox inputfile -r 44100 outputfile [effects]
    output = subprocess.run([
        'sox', input_path, '-r', '44100', output_path,
        # fade
        'fade', 't', '3', '-0',
        # pad
        'pad', '0', str(pause_duration),
        # volume
        'vol', str(gain)
    ])
    return output_path

def concatenate_tracks(temp_path, nr_of_playlist_sets, nr_of_playlist_songs):
    print(f"DEBUG: splitting into {nr_of_playlist_sets} sets")
    nr_of_songs_in_sets = nr_of_playlist_songs // int(nr_of_playlist_sets)
    input_list_full = []
    for i in range(nr_of_playlist_sets):
        input_list_split = []
        for j in range(nr_of_songs_in_sets):
            input_file = temp_path + "/out" + str(i*nr_of_songs_in_sets + j+1) + ".mp3"
            if not os.path.exists(input_file):
                raise FileNotFoundError(f"Expected input file for concatenation not found: {input_file}")
            input_list_split.append(input_file)
            input_list_full.append(input_file)
        output_path_split = temp_path + "/playlist_part" + str(i + 1) + ".mp3"
        # concatenate files; inputs were resampled on creation to 44100
        output = subprocess.run(['sox', *input_list_split, output_path_split])
        up_one_dir(output_path_split)
        print("Finished part " + str(i + 1))

    output_path_full = temp_path + "/playlist.mp3"
    output = subprocess.run(['sox', *input_list_full, output_path_full])
    up_one_dir(output_path_full)
    return


def volume_inc_gain_calc(amp_base, rms_amp):
    gain = amp_base/rms_amp
    return gain

def extract_rms_amp(media_path):
    rms_amp = float(sox.Transformer().stat(media_path)['RMS amplitude'])
    return rms_amp

def rename_playlist(new_name, nr_of_sets):
    for i in range(nr_of_sets):
        old_file_split = Path("playlist_part" + str(i + 1) + ".mp3")
        new_file_split = Path(new_name + '_part' + str(i + 1) + ".mp3")
        audiofile = eyed3.load(old_file_split)
        audiofile.tag.track_num = i + 1 
        audiofile.tag.title = os.path.splitext(new_file_split)[0]
        audiofile.tag.artist = "Various Artists"
        audiofile.tag.album_artist = "Various Artists"
        audiofile.tag.genre = "Various"
        audiofile.tag.save()
        os.replace(old_file_split,new_file_split)
    old_file_full = "playlist.mp3"
    new_file_full = new_name + ".mp3"
    audiofile = eyed3.load(old_file_full)
    audiofile.tag.track_num = 1
    audiofile.tag.title = os.path.splitext(new_file_full)[0]
    audiofile.tag.artist = "Various Artists"
    audiofile.tag.album_artist = "Various Artists"
    audiofile.tag.genre = "Various"
    audiofile.tag.save()
    os.replace(old_file_full, new_file_full)

def randomize_playlist_order(files):
    random.shuffle(files)
    return files

def calculate_playlist_length(playlist_length, nr_of_spotify_songs):
    if playlist_length == None:
        nr_of_playlist_songs = nr_of_spotify_songs
    else:
        nr_of_playlist_songs = playlist_length
    return nr_of_playlist_songs

def main():
    args = parse_args_config()
    print(f"DEBUG: sets = {args.sets}")
    amp_base = 0.25
    iteration = 0
    media_config_file = "media.yaml"
    media_path = 'songs'
    temp_path = 'temp'
    
    download_spotify_playlist(media_path, args.playlist)
    files, nr_of_spotify_songs = find_media_filenames(media_path)
    edit_media_config_file(media_config_file, files)
    media_config = extract_media_config(media_config_file)
    nr_of_playlist_songs = calculate_playlist_length(args.playlist_length, nr_of_spotify_songs)
    if args.randomize == True:
        randomize_playlist_order(files)
    print("Trimming tracks")
    for file in files:
        if iteration == nr_of_playlist_songs:
            break
        iteration += 1
        if file not in media_config:
            raise Exception(f'No config found for {file}')
        print(file)


        start_time = media_config[file].get('start_time')
        trimmed_track = temp_path + "/trimmed" + str(iteration) + ".mp3"
        """
        if file == "Daft Punk - One More Time.mp3":
            trimmed_track = trim_tracks(media_path, temp_path, file, 95, start_time, iteration)
        else:
        """
        trimmed_track = trim_tracks(media_path, temp_path, file, args.song_duration, start_time, iteration)
        rms_base = extract_rms_amp(trimmed_track)
        gain = volume_inc_gain_calc(amp_base, rms_base)
        edited_track = fade_pad_volume_tracks(temp_path, args.pause_duration, gain, iteration)

    print("Finished cutting tracks")
    concatenate_tracks(temp_path, args.sets, nr_of_playlist_songs)
    rename_playlist(args.playlist_name, args.sets)
    print("Finished playlist")
    if args.delete_folder == True:
        delete_temp_folder('temp')
        delete_temp_folder('songs')

if __name__ == '__main__':
    main()