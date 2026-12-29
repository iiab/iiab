<?php
/*
*  upload-file.php
*  Upload2USB App - Process Submission
*/

$title = "Upload to USB Results";
include("upload2usb.php");

// Keep uploaded folders and files writable on native Linux USB drives so they
// remain usable when the drive is moved to another system.
umask(0000);

//get folder path where file will be stored
$target_folder_path = getTargetFolderPath(1);
$uploaded_filename = basename($_FILES["uploaded_file"]["name"]);
$target_file = $target_folder_path . "/" . $uploaded_filename;
$upload_ok = 1;
$upload_msg = "";
$upload_msg_short = ""; 

if (!is_uploaded_file($_FILES['uploaded_file']['tmp_name'])) {
    $upload_msg = $upload_msg_short = "No file uploaded!";
    $upload_ok = 0;
} elseif (!isFileMimeTypeAcceptable($_FILES["uploaded_file"]["tmp_name"])) {
    $upload_msg = $upload_msg_short = "You cannot upload zips, executables, xml, or binary files!";
    $upload_ok = 0;
} elseif (file_exists($target_file)) {

    if (!isFileContentUnique($target_folder_path, $_FILES["uploaded_file"]["tmp_name"])) {
         $upload_msg  = $upload_msg_short = "This file already exists!";
	 $upload_ok = 0;
    } else {
         // rename file so name is unique
	 $new_filename = getUniqueFileName($target_folder_path, $uploaded_filename);
    	 $target_file = $target_folder_path . "/" . $new_filename;
    }
}

// Check if $upload_ok is set to 0 by an error
if ($upload_ok == 0) {
  $upload_msg = "&#x274C; Your file was not uploaded. " . $upload_msg;
  $upload_msg_short = "&#x274C; " . $upload_msg_short; 

// if everything is ok, try to upload file
} else {
  if (move_uploaded_file($_FILES["uploaded_file"]["tmp_name"], $target_file)) {
    // On the same filesystem, move_uploaded_file() preserves PHP's 0600
    // temporary-file mode. Set the mode explicitly so the uploaded file stays
    // writable when the drive is moved to another system. FAT/exFAT/NTFS do
    // not allow chmod, but their mount options already make the file writable.
    if (!@chmod($target_file, 0666) && (fileperms($target_file) & 0666) != 0666) {
        error_log("UPLOAD2USB: unable to set mode on $target_file");
    }
    $upload_msg = "&#x1F60A; &#x2705; Your file <span style=\"font-weight:bold; font-style:italic;\">". htmlspecialchars( $uploaded_filename ). "</span> was successfully uploaded!";
    $upload_msg_short = "&#x2705; Your file was uploaded!"; 
  } else {
    $upload_ok = 0;
    $exception_data = [
      'usb_count' => -1,
      'exception_msg' => 'There was an error uploading your file. <br/><br/>'
    ];

    throw new RuntimeException(json_encode($exception_data));
  }
}

$file_count = getFileCount($target_folder_path);
$referring_url = explode('?',$_SERVER['HTTP_REFERER'])[0];

// Always redirect back to referring page with status parameters
$query_string = 'upload_ok=' . urlencode($upload_ok) . '&upload_msg=' . urlencode($upload_msg);
header('Location:' . $referring_url . '?' . $query_string);
?>
